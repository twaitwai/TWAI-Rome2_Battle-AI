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
import twai_cavloose as LO    # SCV1 fix 22.12.: free missiles are a target too (switch LO.LOOSE_ON)
import twai_dplroute as DPC   # DPL3c: the pack never takes a trap street (DPL6: unless no other way and the army is rider-heavy)
import twai_dplthru as DT     # DPL6: a rider-heavy army with no way round the traps rides through them (switch DT.DPL6_ON)
import twai_forecast as FC
import twai_route as RT
import twai_streets as STR
import twai_vilrider as VRL   # VIL4d fix 15.12.: the riders of a village attack (switch VIL4D_RIDER_SIDES_ON)
import twai_stageslot as STS   # STS1: spots beside each other by the real widths (switch STS.STS1_ON)
import twai_strength as STR1M
import twai_throat as THR   # THR1: spears in the gate throat, riders back out, idle riders (switch THR.THR1_ON)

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
SCV1_RH_PACK_ON = True       # SCV1 fix 21.12. (owner 21.12.): equipment crews are no fit foot; riders only: one pack check, else withdraw
SCV1_WALLFOOT_ON = True      # SCV1 fix 21.12.b (owner test 20261221_134418): tower and ladder carriers storm the wall:
                             # they are fit foot; only gate and engine crews (ram, engine) are not (owner: riders and missiles only)
_WALL_EQ = ("tower", "ladder")
SCV1_RAMFOOT_ON = True       # SCV1 fix 21.12.c (owner 21.12.: "den sinn sehe ich nicht"): ram and engine crews are
                             # fit foot too; they secure the gate once it breaks, and no withdraw while they ram
SCV1_RH_PACK_S = 10          # as twai_cspack.PK_HOLD_S: one pack decision per 10 s; two "no" in a row withdraw the army
SCV1_FOOT_FAR_M = 200.0      # guessed (owner 21.12.): a foot unit farther than this from the sector gate is no gate foot ...
SCV1_FOOT_NEAR_M = 20.0      # ... until it is this much closer again (no flicker on the border)
SCV1_FOOT_STAGE_M = 60.0     # as twai_siege.ATT_STAGE_NEAR_M: foot at the staging line (out of tower range, often 200 m+) is not far
SCV1_PACK_R = 0.9            # owner 21.12.: the rider pack attacks the gate area from this local power ratio (not FC's bar)
SCV1_PACK_FREE_S = 120       # guessed (owner 21.12.): two "no" and the assault this long running: withdraw without contact
SCV1_PACK_IN_ON = True       # SCV1 fix 21.12.: gate area clear but no open way for a single rider: the pack weighs the fronts inside
SCV1_PACK_KEEP_ON = True     # SCV1 fix 21.12.: a pack riding in keeps its yes (whole pack counted) until the ratio is clearly low
SCV1_PACK_KEEP_R = 0.7       # guessed (owner 21.12.): ... below this ratio the committed pack says no and rides back to its gather point
SCV1_FW_ON = True            # SCV1 fix 21.12. b (owner 21.12.): own foot clearly too weak for the city: the riders go in with the foot wave
SCV1_FW_R = 0.5              # guessed (owner 21.12.): own foot power below this share of the defenders near the gate and its ways is too weak ...
SCV1_FW_OUT = 0.65           # guessed: ... and stays so until the share rises above this (no flicker)
SCV1_FW_M = 250.0            # guessed: defenders inside this near the inner gate side or the way to the square count
SCV1_FW_WAY_M = 60.0         # guessed: ... "near the way": this close to the gate's way to the square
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
    weak = fw_on(tac, st)       # SCV1 fix 21.12. b: the foot is too weak: no hold and pin to wait for (gate area, THR1 stay)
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
    elif held or byp or weak:
        taken[name] = True
    free = LO.ids(sa, st, live, entry) if taken.get(name) and not near and not pin else []   # SCV1 fix 22.12.: free missiles
    if taken.get(name) and not near and (pin or byp or weak or free):
        m["open_t"][name] = now
        why = "own foot (%s) holds the gate area and pins %s" % (held[0]["id"], ", ".join(pin)) if held and pin else (
            "rider army, no fit foot to wait for: free of enemies" if byp else
            "own foot too weak for the city, the riders go in with it: free of enemies" if weak else
            "the gate area was held, own foot pins %s" % ", ".join(pin) if pin else
            "the gate area was held, free missiles without a spear near them: %s" % ", ".join(free))
    elif near:
        why = "%s stands in the gate area (%.0f m from the inner gate side, %.0f m from the riders' spot)" % (
            near[0]["id"], _d(_p(near[0]), inner), _d(_p(near[0]), base))
    elif not taken.get(name):
        why = "no own foot inside within %.0f m of the gate" % SCV1_HOLD_M
    else:
        why = "own foot pins no enemy inside yet"
    t = m["open_t"].get(name)
    ok = not near and t is not None and now - t <= SCV1_OPEN_KEEP_S     # an enemy in the gate area closes it at once
    if ok and THR.closed(sa, st, foes, entry):    # THR1: enemy spears in the gate throat close it for riders, bypass too
        ok, why = False, "THR1: " + THR.reason(sa, entry)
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


def spot(sa, entry, uid, u=None):
    """The spot of rider uid outside the gate: _base, side by side by slot (0, +1, -1, +2 ...)."""
    m, c = _mem(sa), sa.tac.city
    i = m["slot"].setdefault(uid, len(m["slot"]))
    step = STS.gate_step(sa, [u] if u else [], SCV1_SPOT_SIDE_M)   # STS1 (owner 21.12.): the real rider widths
    key = (entry["name"], i, round(step))
    if key not in m["spots"]:
        base, gp = _base(sa, entry), tuple(entry["pos"])
        v = (base[0] - gp[0], base[1] - gp[1])
        L = math.hypot(*v) or 1.0
        sd = m["spots"].get((entry["name"], "side"))   # fix 06.12.: beside the foot, the next spots farther out
        if STS.STS1_ON:
            m["spots"][key] = STS.gate_spot(sa, i, base, (v[0] / L, v[1] / L) if L > 1.0 else (0.0, 1.0), sd, step)
            return m["spots"][key]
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
    if why != "waits for the gate":
        mm = _mem(sa)
        if now - mm.get("noway", -99999) > 2 * SCV1_RETRY_S:
            mm["noway0"] = now      # the first refusal of this row
        mm["noway"] = now           # SCV1 fix 21.12.: the street net refused a rider (rh_pack, _pack_inside)
    if c.is_inside(here[0], here[1]) is True:
        if THR.idle(sa, st, u, entry, add, foes, why):    # THR1: idle inside 15 s: soft target or back to its gate
            return "go"
        add(CA._halt(name, uid), "street net: holds where it stands (SCV1: %s)" % why)
        _say(sa, ("halt", uid, why), now, "%s holds where it stands in the city: %s" % (uid, why))
        return "halt"
    q = getattr(sa, "_gq1", None)
    s = q.gates.get(gate) if q is not None else None
    if s and s.get("head") == uid:
        q.gates[gate] = {}
        _mem(sa)["retry"][uid] = now + SCV1_RETRY_S
        tac.log(LBL + "%s gives %s back (%s), waits at its spot outside, next try in %d s" % (uid, gate, why, SCV1_RETRY_S))
    to = spot(sa, entry, uid, u)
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
    STS.gate_step(sa, free, SCV1_SPOT_SIDE_M)
    live = STR.Spread.live(sa, foes)
    open_ = is_open(sa, st, foes, entry)
    THR.note(sa, st, free, entry)    # THR1: riders seen outside came from outside
    ride = set()
    for u in free:
        uid, inside = u["id"], c.is_inside(u["x"], u["z"]) is True
        mo = None if _riding(sa, uid) or not inside else __import__("twai_scvspear").melee_out(tac, st, u, live, st["tick"])
        if _riding(sa, uid):
            ride.add(uid)
        elif mo is not None:   # SCV1 fix 15.12. (twai_scvspear): a rider is not kept in melee with refused spears
            mo = THR.fix_out(sa, st, u, mo, entry)    # THR1: from outside: back out through the entry, not into the city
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
        mates |= LO.mates(sp, sa, st, u, pl)      # SCV1 fix 22.12.: free missiles: the riders go one after the other, together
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
    if now - t0 >= LO.hold_s(sp, uid, SCV1_HOLD_S):      # SCV1 fix 22.12.: longer while the next rider comes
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


def rh(tac, st, say=True):
    """Once per tick: {on, bypass, share, fit, riders}. on: the army is rider-heavy (rider share of the men-weighted power,
    the general not counted, at least SCV1_RH_SHARE; latched until it falls SCV1_RH_OUT below) or no fit foot unit is
    left while riders live. fit: melee foot units alive with at least SCV1_RH_FOOT_MEN men. bypass: on and (no fit foot
    or a village attack): the foot rules of this module do not wait for foot. Logs when the state changes (say False: no
    log line, DPL6 asks it in the field, twai_dplthru.heavy)."""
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
            elif u.get("kind") == "inf" and (u.get("men") or 0) >= SCV1_RH_FOOT_MEN and tac.eff_role(u) not in _NOT_FIT \
                    and not crew(tac, st, u) and not foot_out(tac, st, u):    # SCV1 fix 21.12.: no ram crew, no broken or far unit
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
    if say and m["said"] != key:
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
    return list(F.values()) if (bypass(sa, st) or fw_on(sa.tac, st)) else pinned   # fix 21.12. b: weak foot too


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
               and tac.eff_role(u) not in _NOT_FIT and sa.kinds.get(u["id"]) not in _EQUIP + ("unknown",)
               and not crew(tac, st, u) and not foot_out(tac, st, u)]     # SCV1 fix 21.12.: crews, broken and far units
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


# ---------------------------------------------------------------- SCV1 fix 21.12. (owner game test 21.12.)
# The army had 9 riders, 2 spears and 2 ram crews: rh counted the ram crews as fit foot (4 fit), so the bypass stayed off
# and the riders waited for foot that never holds the gate area. 1. A unit that carries or holds siege equipment is no
# fit foot (crew). 2. The gate stays secured first (is_open, THR1: unchanged). 3. Riders and missiles only (bypass, no
# village): the riders as ONE pack weigh the enemies in the gate area (the strongest spear first, his support within
# FC_HELP_M and the joiners by twai_forecast, KU1 bar) once per SCV1_RH_PACK_S. Yes: gate closed: the rh_burn job;
# gate open: the free riders attack the gate area as a pack, is_open lets them in once it is clear. Two "no" in a row:
# twai_cityatt.step withdraws the army (the SG1 city.11 withdraw path). Logs "SCV1 fix rider pack: ".
PKL = "SCV1 fix rider pack: "


def crew(tac, st, u):
    """True when u carries or holds siege equipment: an equipment guess (twai_siege kinds, not shown empty), the crew of
    a vehicle still on the field, a take-over or an equipment job. Never raises; False without a siege attack."""
    try:
        sa = tac.__dict__.get("siege_attack")
        if not SCV1_RH_PACK_ON or sa is None:
            return False
        uid = u["id"]
        if SCV1_RAMFOOT_ON:
            return False   # SCV1 fix 21.12.c: every crew is foot
        if SCV1_WALLFOOT_ON:
            return _gate_crew(sa, st, uid)
        if uid in (getattr(sa, "jobs", None) or {}) or uid in (getattr(sa, "reocc", None) or {}):
            return True
        if (getattr(sa, "kinds", None) or {}).get(uid) in _EQUIP + ("unknown",) and uid not in getattr(sa, "no_equip", ()):
            return True
        veh = st.get("vehicles") or {}
        return any(c == uid and i in veh for i, c in (getattr(sa, "veh_crew", None) or {}).items())
    except Exception:  # noqa
        return False


def _gate_crew(sa, st, uid):
    """SCV1 fix 21.12.b: crew() with SCV1_WALLFOOT_ON: only a unit bound to a gate or engine is no fit foot. A wall piece job,
    a tower or ladder (guess or vehicle kind) or an unknown guess is foot that storms the wall and counts as fit."""
    vk = getattr(sa, "veh_kind", None) or {}
    j = (getattr(sa, "jobs", None) or {}).get(uid)
    if j is not None and j.get("what") != "wall piece":
        return True
    r = (getattr(sa, "reocc", None) or {}).get(uid)
    if r is not None and vk.get(r.get("i")) not in _WALL_EQ + (None,):
        return True
    k = (getattr(sa, "kinds", None) or {}).get(uid)
    if k in ("ram", "engine") and uid not in getattr(sa, "no_equip", ()):
        return True
    veh = st.get("vehicles") or {}
    try:
        return any(c == uid and i in veh and vk.get(i) in ("ram", "engine")
                   for i, c in (getattr(sa, "veh_crew", None) or {}).items())
    except Exception:  # noqa
        return False


def foot_out(tac, st, u):
    """SCV1 fix 21.12. (owner 21.12.): the reason text when the foot unit u is no fit gate foot, else "". 1. About to rout or
    broken: H1 break score at the "about to rout" band or combat state 5 (a routing unit never counts anyway). 2. Farther
    than SCV1_FOOT_FAR_M from the sector gate, or SCV1_FOOT_STAGE_M beyond the staging line when that lies farther out (back
    SCV1_FOOT_NEAR_M closer it counts again); siege attacks only. Logs
    once per unit and reason. Never raises."""
    try:
        if not SCV1_RH_PACK_ON:
            return ""
        h1, uid, why, kind = getattr(tac, "h1", None), u["id"], "", ""
        if h1 is not None:
            lv, sc = h1.level(uid), h1.score(uid)
            CS = __import__("twai_combatstate")
            if (lv is not None and lv >= 5) or (sc is not None and sc >= CS.BANDS[0][0]):
                why = kind = "about to rout" if (lv or 0) < 5 else "broken"
        sa = tac.__dict__.get("siege_attack")
        far = tac.__dict__.setdefault("_scv1_far", set())
        if not why and sa is not None and tac.__dict__.get("_vilsa") is None and (getattr(sa, "sector", None) or {}).get("gate"):
            gp = tuple(sa.sector["gate"]["pos"])
            lim = SCV1_FOOT_FAR_M
            if SCV1_PACK_IN_ON and sa.tac.city.is_inside(u["x"], u["z"]) is True:
                lim = float("inf")      # inside the walls: it came through the gate, never "far" (the rule is for foot outside)
            if (sa.sector or {}).get("stage"):
                lim = max(lim, _d(tuple(sa.sector["stage"]), gp) + SCV1_FOOT_STAGE_M)   # the army waits at the staging line
            d = _d(_p(u), gp)
            if d > lim or (uid in far and d > lim - SCV1_FOOT_NEAR_M):
                far.add(uid)
                why, kind = "%.0f m from the gate" % d, "far"
            else:
                far.discard(uid)
        if why:
            said = tac.__dict__.setdefault("_scv1_footsaid", set())
            if (uid, kind) not in said:
                said.add((uid, kind))
                tac.log(RHL + "%s is no gate foot (%s)" % (uid, why))
        return why
    except Exception:  # noqa
        return ""


def foot_inside(sa, st):
    """The fit melee foot units (as rh counts them) that are inside the walls."""
    tac, c = sa.tac, sa.tac.city
    return [u for u in tac.own(st) if u.get("kind") == "inf" and not u.get("routing") and (u.get("men") or 0) >= SCV1_RH_FOOT_MEN
            and not _is_gen(tac, u) and tac.eff_role(u) not in _NOT_FIT and c.is_inside(u["x"], u["z"]) is True
            and not crew(tac, st, u) and not foot_out(tac, st, u)]


def _pack_gate(sa, st):
    c = sa.tac.city
    if sa.open_gates:
        stage = (sa.sector or {}).get("stage") or c.plaza
        return min([g for g in c.gates if g["name"] in sa.open_gates], key=lambda g: _d(g["pos"], stage)), True
    return sa.sector["gate"], False


def _pack_area(sa, st, foes, gate):
    """The enemies that keep the gate shut for the riders, a superset of is_open's near: ground enemies within
    SCV1_HOLD_M of the gate, within SCV1_CLEAR_M of its inner side or of the riders' spot, and THR1's throat spears."""
    tac, gp = sa.tac, tuple(gate["pos"])
    pts = [(gp, SCV1_HOLD_M)]
    for f in (lambda: tuple(sa.inner_target(gate)), lambda: tuple(_base(sa, gate))):
        try:
            pts.append((f(), SCV1_CLEAR_M))
        except Exception:  # noqa
            pass
    out = [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
           and tac.elevated(e) is not True and any(_d(_p(e), q) <= r for q, r in pts)]
    try:
        out += [e for e in THR.spears(sa, st, foes, gate) if e not in out]
    except Exception:  # noqa
        pass
    return out


def _pack_inside(sa, st, foes, gate, live, m):
    """SCV1 fix 21.12. (crash_0344: 32 riders admitted, 32 gave the gate back): the gate is open, its area is clear, but the
    street net has no way for a single rider (every front holds spears): the pack weighs the fronts in the city instead.
    [(metres by the streets, enemies)], the nearest first; streets of other spear fronts and trap streets are closed.
    [] while no rider was refused lately or a rider still rides (the street net goes on)."""
    if not SCV1_PACK_IN_ON:
        return []
    now, t, c = st["tick"], _mem(sa).get("noway"), sa.tac.city
    if any(_riding(sa, u["id"]) for u in live):
        _mem(sa).pop("noway", None)     # a rider found a way: a new row of refusals starts
        t = None
    if not m.get("in") and (t is None or now - t > 2 * SCV1_RETRY_S):
        return []
    if m.get("foot") and not m.get("weak") and not m.get("in") and now - _mem(sa).get("noway0", now) < SCV1_RH_PACK_S:
        return []       # own foot fights inside: its pins get their time first (CA_PIN_S), then the pack is asked
    en, out = STR.Spread.live(sa, foes), []
    if not en:
        return []
    inner = tuple(sa.inner_target(gate))
    if getattr(c, "nodes", None):
        F, n = STR.fronts(c, en), c.node_at(inner[0], inner[1], near_m=120.0)
        for fr in F.values():
            ws = [STR.path(c, {n: 0.0}, q, _pack_shut(sa, F, fr)) for q in _ends(fr)] if n is not None else []
            ws = [w[0] for w in ws if w is not None]
            if ws:
                out.append((min(ws), fr["foes"]))
    if not out:     # no street net or no front to reach: his men in the city are one group
        out = [(min(_d(_p(e), inner) for e in en), en)]
    return sorted(out, key=lambda q: (q[0], q[1][0]["id"]))


def _ends(fr):
    return [fr["node"]] if fr["edge"] is None else [fr["edge"]["a"], fr["edge"]["b"]]


def _pack_shut(sa, F, fr):
    """Street ids the pack never takes on its way to the front fr: traps (DPL3c) and the streets of other spear fronts."""
    c, out = sa.tac.city, set()
    for f2 in F.values():
        if f2["key"] != fr["key"] and any(CA.is_spear(sa.tac, e) for e in f2["foes"]):
            out |= STR.front_edges(c, f2)
    return (out - STR.front_edges(c, fr)) | set(DPC.trap_ids(c))


def _pack_way(sa, st, foes, gate, u, x, m):
    """The street points still ahead of rider u on its way to the enemy x (gate first when it stands outside), None without
    a way. Planned once per target (again when x left its place by SCV1_STRIKE_M): points passed are never ridden again."""
    c, sp, w = sa.tac.city, getattr(sa, "spread", None), m.setdefault("ways", {}).get(u["id"])
    if sp is None or not getattr(c, "nodes", None):
        return None
    if w is None or w["x"] != x["id"] or _d(w["at"], _p(x)) > SCV1_STRIKE_M:
        F = STR.fronts(c, STR.Spread.live(sa, foes))
        fr = next((f for f in F.values() if any(e["id"] == x["id"] for e in f["foes"])), None)
        k, src, pre, _ref = sp.start(sa, u, gate)
        av = _pack_shut(sa, F, fr) if fr is not None else ()
        ws = [q for q in (STR.path(c, src, n, av) for n in _ends(fr)) if q is not None] if fr is not None and k is not None else []
        thru = False
        if not ws and fr is not None and k is not None and DT.heavy(sa.tac, st):    # DPL6: no way round the traps: through them
            with DPC.lift():
                ex = DPC.cav_net(c, (), None)[1]
                ws = [q for q in (STR.path(c, src, n, _pack_shut(sa, F, fr), ex) for n in _ends(fr)) if q is not None]
            thru = bool(ws)
        if not ws:
            return None
        pick = min(ws, key=lambda q: DT.key(c, q, thru))
        if thru:
            DT.note(sa.tac, st, u["id"], c, pick[1])
        pts = [tuple(q) for q in pre] + RT.knots(c, pick[1], None, last_node=False)
        w = m["ways"][u["id"]] = {"x": x["id"], "at": _p(x), "pts": pts}
    P = w["pts"]
    while P and (_d(_p(u), P[0]) <= 20.0 or (len(P) > 1 and _d(_p(u), P[1]) <= _d(P[0], P[1]))):
        P.pop(0)
    return list(P)


def _pack_ride(sa, st, foes, gate, live, ids, x, m, add):
    """The pack rides at x in the city: by the streets, gathers SCV1_STRIKE_M before it (SCV1_HOLD_S at most), then all
    attack; a rider in melee fights on where it is (NR1)."""
    tac, now = sa.tac, st["tick"]
    en = STR.Spread.live(sa, foes)
    out = [e for e in foes if tac.city.is_inside(e["x"], e["z"]) is not True]
    if m.get("x0") != x["id"]:
        m.update(x0=x["id"], arr=None, rel=False, ways={}, gp=None)
    if m["arr"] is None and any(_d(_p(u), _p(x)) <= SCV1_STRIKE_M for u in live):
        m["arr"] = now
        m["gp"] = _p(min(live, key=lambda u: _d(_p(u), _p(x))))     # the gather point (a "no" sends the pack back here)
    if m["arr"] is not None and (now - m["arr"] >= SCV1_HOLD_S or any(tac.contacts(u, en) for u in live)
                                 or all(_d(_p(u), _p(x)) <= SCV1_MATE_M for u in live)):
        m["rel"] = True
    for u in live:
        if u["id"] not in ids or tac.contacts(u, out):      # melee outside the city: keeps it, as at the gate area
            continue
        uid, con, name = u["id"], tac.contacts(u, en), "Rider pack %s" % u["id"]
        way = None if con or _d(_p(u), _p(x)) <= SCV1_STRIKE_M else _pack_way(sa, st, foes, gate, u, x, m)
        if way is not None:
            _march(add, name, uid, _p(x), way, "rider pack: rides by the streets at %s (SCV1 fix 21.12.)" % x["id"])
        elif con or m["rel"] or _d(_p(u), _p(x)) > SCV1_STRIKE_M:
            tg = x["id"] if not con or any(e["id"] == x["id"] for e in con) else con[0]["id"]
            add({"name": name, "units": [uid], "task": "attack", "target": tg, "run": True, "on_target_lost": "halt"},
                "rider pack: attacks %s in the city (SCV1 fix 21.12.)" % tg)
        else:
            add(CA._halt(name, uid), "rider pack: waits %.0f m before %s for the others (SCV1 fix 21.12.)" % (
                _d(_p(u), _p(x)), x["id"]))


def rh_pack(sa, st, free, foes, add):
    """twai_cityatt.step (owner rule 3, 21.12.): a siege army with riders and missiles only. None = the old path goes on
    (no pack question, or the pack may take the gate); a text = the army withdraws (the caller does it)."""
    try:
        tac, now = sa.tac, st["tick"]
        m = _mem(sa).setdefault("pack", {"t": None, "go": True, "no": None, "r": 0.0, "a0": None})
        if sa.phase not in ("assault", "breach", "city") or (m["a0"] is not None and m["a0"] > now):
            m["a0"] = None          # the assault clock (owner rule 3): runs while the assault phase or a later one is on
        elif m["a0"] is None:
            m["a0"] = min(now, getattr(sa, "phase_t", now)) if sa.phase == "assault" else now
        byp = bypass(sa, st)
        # rider-heavy army whose fit foot is inside: the pack is asked about the fronts inside only, a "no" = the riders wait
        m["foot"] = not byp and SCV1_PACK_IN_ON and SCV1_RH_PACK_ON and rh(tac, st)["on"] and bool(foot_inside(sa, st))
        m["weak"] = _fw_pack(sa, st, foes) if not byp and SCV1_PACK_IN_ON else False    # fix 21.12. b: weak foot, its wave goes in
        m["foot"] = m["foot"] or m["weak"]
        if not (SCV1_RH_PACK_ON and SCV1_RH_ON and SCV1_ON) or not (byp or m["foot"]) or tac.__dict__.get("_vilsa") is not None \
                or sa.phase not in ("assault", "breach", "city") or (
                    not m["weak"] and any(j.get("what") == "gate" for j in sa.jobs.values())):   # weak: a ram at another gate is no reason to wait
            m.update({"t": None, "go": True, "no": None, "x": None, "in": False})      # no pack question (a ram still works at the gate: it goes first)
            return None
        gate, opened = _pack_gate(sa, st)
        area = _pack_area(sa, st, foes, gate)
        if m["foot"] and area:
            if not m.get("in"):
                return None     # the gate area is the foot's job as long as it is there
            area = []           # the pack is on its ride in the city: it goes on
        keep2 = __import__("twai_gatequeue").support_ids(sa)     # GQ1c fix f: two riders may be kept for the second gate
        live = [u for u in tac.own(st) if tac.is_cav_unit(u) and not _is_gen(tac, u) and not u.get("routing")
                and (u.get("men") or 0) > 0 and u["id"] not in keep2]
        groups = [area] if area else [g for _w, g in _pack_inside(sa, st, foes, gate, live, m)] if opened and live else []
        if not groups:
            m.update({"no": None, "in": False, "x": None})
            return None
        if not live:
            return None
        inside = not area
        xs = [max(g, key=lambda e: (bool(CA.is_spear(tac, e)), STR1M.ratio_power(tac, e), e["id"])) for g in groups]
        x = xs[0]
        if inside:      # the front of the last decision first (no flicker between two fronts)
            x = next((e for g in groups for e in g if e["id"] == m.get("x")), None)
            xs = xs if x is None else [x] + [e for g, e in zip(groups, xs) if x not in g]
        if x is None or m["t"] is None or now - m["t"] >= SCV1_RH_PACK_S or bool(m.get("in_said")) != inside:
            lead = max(live, key=lambda u: (STR1M.ratio_power(tac, u), u["id"]))
            best = None
            held = inside and m.get("in") and x is not None and SCV1_PACK_KEEP_ON    # committed: the pack rides at x already
            mates = tuple(sorted(u["id"] for u in live if u is not lead))
            for e in ([x] if held else xs):        # the nearest group the pack can beat, else the one with the best ratio
                _fgo, r = FC.decide(tac, st, lead, e, foes, tac.own(st), mates=mates, who="SCV1 pack",
                                    whole=mates if held else ())    # committed: every pack rider counts in full
                # owner 21.12.: the pack's own bar is the ratio (SCV1_PACK_R), not FC's; safety stays: no go when FC found no escape
                esc = tac.__dict__.get("_fc_esc") is not False
                go = r >= (SCV1_PACK_KEEP_R if held else SCV1_PACK_R) and esc   # committed: no only clearly below the bar
                if best is None or go or r > best[1]:
                    best = (e, r, go, esc)
                if go:
                    break
            x, r, go, esc = best
            m["no"] = None if go or m["foot"] else (m["no"] if m["no"] is not None else now)   # foot inside: never a withdraw
            if go != m["go"] or m["t"] is None or (inside and (go or not m.get("in_said")) and m.get("x") != x["id"]):
                n = len(next(g for g in groups if x in g)) - 1
                yes = "the pack rides in and attacks it" if inside else "the pack takes the gate" + (
                    ", attacks the gate area" if opened else ", burns it")
                tac.log(PKL + "%d riders against %s at %s (+%d %s): ratio %.2f (bar %.2f%s): %s" % (
                    len(live), x["id"], gate["name"], n, "at its front in the city, the street net refuses single riders"
                    if inside else "in the gate area", r, SCV1_PACK_KEEP_R if held else SCV1_PACK_R, (
                        ", riding at it" if held else "") + ("" if esc else ", no escape"),
                    yes if go else "too weak, %s%sdecision again in %d s" % (
                        "back to the gather point, " if held and m.get("gp") else "",
                        "own foot fights inside, the riders wait, " if m["foot"] else "", SCV1_RH_PACK_S)))
            if held and not go:
                m["back"] = m.get("gp")
            m.update({"t": now, "go": go, "r": r, "x": x["id"], "in": inside and go, "in_said": inside})
        if not m["go"] and m.get("back"):        # a committed pack said no: back to its gather point (NR1: melee stays)
            ids, en = {f["id"] for f in free}, STR.Spread.live(sa, foes)
            for u in live:
                if u["id"] in ids and not tac.contacts(u, foes):
                    _march(add, "Rider pack %s" % u["id"], u["id"], m["back"], [],
                           "rider pack: too weak now, back to the gather point (SCV1 fix 21.12.)")
            if all(_d(_p(u), m["back"]) <= SCV1_SPOT_SIDE_M or tac.contacts(u, en) for u in live):
                m["back"] = None
        if m["go"]:
            m["back"] = None
        if not m["go"]:
            if m["no"] is not None and now - m["no"] >= SCV1_RH_PACK_S and (
                    __import__("twai_giveup").contact_ok(tac, st) or now - m["a0"] >= SCV1_PACK_FREE_S):   # owner 21.12.: GU2, or 120 s of assault
                return "rider army without foot for the gate: %d riders too weak against %s at %s (ratio %.2f)" % (
                    len(live), x["id"], gate["name"], m["r"])
            return None
        if opened and inside:
            _pack_ride(sa, st, foes, gate, live, {f["id"] for f in free}, x, m, add)
        elif opened:
            ids = {f["id"] for f in free}
            out = [e for e in foes if tac.city.is_inside(e["x"], e["z"]) is not True]
            for u in live:       # a rider in melee outside the city keeps it (GQ1b keep, NR1: one owner a unit)
                if u["id"] in ids and not tac.contacts(u, out):
                    add({"name": "Rider pack %s" % u["id"], "units": [u["id"]], "task": "attack", "target": x["id"],
                         "run": True, "on_target_lost": "halt"}, "rider pack: clears %s at %s (SCV1 fix 21.12.)" % (
                        x["id"], gate["name"]))
        return None
    except Exception as ex:  # noqa
        sa.tac.log(PKL + "error %r, the old orders go on" % (ex,))
        return None


# ---------------------------------------------------------------- SCV1 fix 21.12. b: a weak foot takes the riders with it
# Owner 21.12.: when the own foot is clearly too weak for the city (foot power alone well under the defenders near the
# gate and its ways), the riders go in WITH the foot wave right away and do their job on the street net (Spread._cav_step,
# CA.fit spear fronts, THR1, traps, the force check stay), instead of waiting until the foot pins enemies. A strong foot
# keeps the old order (the foot holds the gate area first, then the riders).
FWL = "SCV1 fix weak foot: "


def _seg_d(p, a, b):
    ax, az, bx, bz = a[0], a[1], b[0], b[1]
    L2 = (bx - ax) ** 2 + (bz - az) ** 2
    k = 0.0 if L2 <= 0 else max(0.0, min(1.0, ((p[0] - ax) * (bx - ax) + (p[1] - az) * (bz - az)) / L2))
    return _d(p, (ax + (bx - ax) * k, az + (bz - az) * k))


def foot_weak(sa, st, foes, entry):
    """Once per tick (SiegeAttack._other_groups, a gate open): True while the own foot (melee and missile foot, not the
    general) has less than SCV1_FW_R of the power (STR1 ratio_power) of the defenders inside within SCV1_FW_M of the inner
    gate side or SCV1_FW_WAY_M of its way to the square; latched until SCV1_FW_OUT. No defender seen or no foot at all: off. Men on the walls
    do not count. Stored for is_open / rh_pinned (tac._scv1_fw); blockade and shun stay: no ride through other enemies. Logs when it changes. Never raises."""
    tac = sa.tac
    m = tac.__dict__.setdefault("_scv1_fw", {"on": False, "tick": None, "r": None})
    try:
        if not (SCV1_ON and SCV1_FW_ON) or entry is None:
            m.update(on=False, tick=st.get("tick"))
            return False
        if m["tick"] == st.get("tick") and m.get("gate") == entry["name"]:
            return m["on"]
        c = tac.city
        inner = tuple(sa.inner_target(entry)) if hasattr(sa, "inner_target") else tuple(entry["pos"])
        try:
            way = [inner] + [tuple(p) for p in tac.gate_route(entry)]
        except Exception:  # noqa
            way = [inner]
        if len(way) < 2:
            way = way + way

        def near(e):
            p = _p(e)
            return _d(p, inner) <= SCV1_FW_M or min(_seg_d(p, way[k], way[k + 1]) for k in range(len(way) - 1)) <= SCV1_FW_WAY_M
        dfd = [e for e in foes if not e.get("routing") and e.get("visible") is not False and e.get("kind") != "ship"
               and (e.get("men") or 0) > 0 and tac.elevated(e) is not True and c.is_inside(e["x"], e["z"]) is True and near(e)]
        foot = [u for u in tac.own(st) if u.get("kind") == "inf" and not u.get("routing") and (u.get("men") or 0) > 0
                and not _is_gen(tac, u)]
        pf = sum(STR1M.ratio_power(tac, e) for e in dfd)
        po = sum(STR1M.ratio_power(tac, u) for u in foot)
        r = po / pf if pf > 0 and foot else None     # no foot at all: no wave to go with, that is the rider army rule (rh)
        on = r is not None and r < (SCV1_FW_OUT if m["on"] else SCV1_FW_R)
        if on != m["on"]:
            tac.log(FWL + ("own foot too weak for the city (foot power %.0f against %.0f of %d defenders near %s, ratio "
                           "%.2f < %.2f guessed): the riders go in with the foot wave and attack along the street net"
                           % (po, pf, len(dfd), entry["name"], r, SCV1_FW_R) if on else
                           "own foot strong enough again (ratio %s): the foot secures the gate first, then the riders"
                           % ("%.2f" % r if r is not None else "-, no defender seen or no foot left")))
        m.update(on=on, tick=st.get("tick"), r=r, gate=entry["name"])
        return on
    except Exception as ex:  # noqa
        tac.log(FWL + "error %r, the old order goes on" % (ex,))
        m.update(on=False, tick=st.get("tick"))
        return False


def fw_on(tac, st):
    """foot_weak of this tick (False when it was not asked this tick or the switch is off)."""
    m = tac.__dict__.get("_scv1_fw") or {}
    return bool(SCV1_ON and SCV1_FW_ON and m.get("on") and m.get("tick") == st.get("tick"))


def _fw_pack(sa, st, foes):
    """rh_pack: True while the riders go in with a too weak foot (a gate open, its wave on the way in)."""
    if not (SCV1_ON and SCV1_FW_ON) or not sa.open_gates or sa.phase not in ("breach", "city"):
        return False
    gate, opened = _pack_gate(sa, st)
    return bool(opened and cav_in(sa, st, foes, gate) and foot_weak(sa, st, foes, gate))


def cav_in(sa, st, foes, entry):
    """twai_siege._other_groups: the riders may get their city orders (GQ1b admission, street net, SCV1 after): phase
    city as before, or (fix 21.12. b) a gate open in phase breach while the foot is too weak and its wave at that gate
    goes in (no wave, or the wave left the hold point). Never raises."""
    try:
        if entry is None:
            return False
        weak = foot_weak(sa, st, foes, entry)
        if sa.phase == "city":
            return True
        if not weak or sa.phase != "breach":
            return False
        w = (getattr(getattr(sa, "_gq1", None), "waves", None) or {}).get(entry["name"])
        return w is None or w.get("go") is not None
    except Exception:  # noqa
        return sa.phase == "city" and entry is not None
