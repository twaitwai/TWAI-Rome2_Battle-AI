"""test_twai_gtatt1812b.py - GT-ATT-1812b: the owner's answers of 18.12. to the open questions of GT-ATT-1812 (owner game
test Attila 18.12., session 20261218_151431).

1. No freeze under fire (SO1F, twai_standoff): missile fire on the line is a stand-off reason at once; the session replay
   (SceneSim, the real Commander) reaches contact in time; no push while GATHER1 gathers. CO1 leaves the late part out of
   its line reference (twai_formation, GATHER1b).
2. One rider pack per army part until it joined (GATHER1P, twai_gather.parts; CS1 per part, twai_cavsweep; the hammer
   wait beside the own part, twai_gather.part_hammers).
3. REAR1 angle window by the part's share of the own army value (REAR1W, twai_reararrive.rear_deg).
4. Mobile shield formations stay on during an attack walk under fire, the line pacers count their speed (UF2b).
5. Rule order GATHER1 / REAR1 / SO1 (coordinator 18.12.): three cases, no standing under fire, no flip-flop.

Session replay (section A): the own units at 15:22:54 (trace t=228), his units from the session's last state (he stood).
The session's MK1212 types are not in the repo unit data; stand-ins by role: ahdath (hoplites with phalanx) ->
Gre_Hoplites, ahdath archers and his crossbows -> 3c_Aux_Archers, lancers and horse archers -> Rom_Equites, his knights ->
Rom_Equites, his spearmen and the late spear infantry -> Car_Libyan_Spears, bodyguards -> Rom_General. His units hold and
his shooters shoot the nearest own foot in range (SceneSim's default AI walks at us, then SO1 would never run). The late
part enters at tick 2. Start: python twai_dev\\tests\\test_twai_gtatt1812b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import twai_scene as S  # noqa: E402  (sets TWAI_GAME to a temp folder before any runtime import)
S.ensure_hashseed()

import twai_arbclaim as ACL  # noqa: E402
import twai_cavsweep as CSW  # noqa: E402
import twai_cmdlead as CL  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_formation as CO  # noqa: E402
import twai_gather as G  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_pikewall as PW  # noqa: E402
import twai_reararrive as RA  # noqa: E402
import twai_standoff as SO  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_underfire as UF  # noqa: E402
import twai_shieldwait as UFC  # noqa: E402
import twai_blockattack as BA  # noqa: E402
import twai_pairfront as PRF  # noqa: E402

DB = S.DB
HOP, ARCH, CAV, GEN, SPEAR = "Gre_Hoplites", "3c_Aux_Archers", "Rom_Equites", "Rom_General", "Car_Libyan_Spears"
SWORD, SHW_SPEAR, SHW_SWORD = "Gal_Shortswordsmen", "3c_Goth_Greuthungi_Elite_Spears", "3c_Pal_Armoured_Swordsmen"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def has(logs, *parts):
    return any(all(p in x for p in parts) for x in logs)


class off:
    """Context: module switches False (or a value) for the block."""

    def __init__(self, *pairs, value=False):
        self.pairs, self.value, self.old = pairs, value, []

    def __enter__(self):
        for mod, name in self.pairs:
            self.old.append((mod, name, getattr(mod, name)))
            setattr(mod, name, self.value)
        return self

    def __exit__(self, *exc):
        for mod, name, v in reversed(self.old):
            setattr(mod, name, v)


# ------------------------------------------------------------------ A. the session replay (SceneSim, real Commander)
MAIN = [("A1.1", GEN, 481, 38), ("A1.2", HOP, -18, -94), ("A1.3", HOP, 14, -82), ("A1.4", HOP, 51, -81),
        ("A1.5", HOP, 85, -76), ("A1.6", ARCH, -6, -132), ("A1.7", ARCH, 24, -117), ("A1.8", ARCH, 95, -112),
        ("A1.9", CAV, 61, 68), ("A1.10", CAV, 289, 28), ("A1.11", CAV, -70, -56), ("A1.12", CAV, -83, -70),
        ("A1.13", CAV, -168, -80), ("A1.14", CAV, -128, -100), ("A1.15", CAV, -154, -108), ("A1.16", CAV, -182, -103)]
LATE = [("A1.17", GEN, 391, -28), ("A1.18", SPEAR, 615, 277), ("A1.19", HOP, 610, 171), ("A1.20", HOP, 637, 182),
        ("A1.21", SPEAR, 653, 247), ("A1.22", HOP, 646, 184), ("A1.23", HOP, 655, 173), ("A1.24", HOP, 666, 186),
        ("A1.25", ARCH, 760, 208), ("A1.26", SPEAR, 688, 131), ("A1.27", ARCH, 773, 205), ("A1.28", ARCH, 744, 123),
        ("A1.29", CAV, 343, 134), ("A1.30", CAV, 359, 194), ("A1.31", ARCH, 740, 116), ("A1.32", CAV, 312, 85),
        ("A1.33", CAV, 384, 250), ("A1.34", ARCH, 731, 114)]
HIS = [("E1.1", GEN, 102, 246), ("E1.2", SPEAR, 73, 245), ("E1.3", SPEAR, 51, 245), ("E1.4", SPEAR, 27, 245),
       ("E1.5", SPEAR, 2, 245), ("E1.6", ARCH, 202, 210), ("E1.7", ARCH, 135, 210), ("E1.8", ARCH, 68, 210),
       ("E1.9", ARCH, -6, 210), ("E1.10", ARCH, -86, 210), ("E1.11", SPEAR, 55, 226), ("E1.13", CAV, 19, 228),
       ("E1.14", CAV, 91, 228), ("E1.15", CAV, -15, 228)]
BLOCK = ("A1.2", "A1.3", "A1.4", "A1.5")


def stand_shoot(reach=40.0):
    """His unit holds; a shooter shoots the nearest own foot in range (else the nearest unit in range); melee in reach."""
    def s(sim, e):
        mine = [a for a in sim.live("A") if not a.routing]
        if not mine:
            e.order = ("halt", None)
            return True
        near = min(mine, key=lambda a: math.dist(a.pos(), e.pos()))
        d = math.dist(near.pos(), e.pos())
        if (e.rng or 0) > 0 and e.ammo > 0:
            ft = [a for a in mine if a.kind != "cav" and S.FIRE_MIN_M < math.dist(a.pos(), e.pos()) <= e.rng]
            if ft:
                near = min(ft, key=lambda a: math.dist(a.pos(), e.pos()))
                d = math.dist(near.pos(), e.pos())
        if (e.rng or 0) > 0 and e.ammo > 0 and S.FIRE_MIN_M < d <= e.rng:
            e.order = ("attack", near.id, None)
        elif d <= reach:
            e.order = ("attack", near.id, "melee")
        else:
            e.order = ("halt", None)
        return True
    return s


def replay(ticks=300, late_at=2):
    """-> dict: contact tick, advance tick, block distance at the advance, longest stand of a block member under fire
    without contact, rider move flips (ARB0 meter), A1.9's move flips, mixed packs, logs."""
    units = [S.unit(*a) for a in MAIN] + [S.unit(*a) for a in HIS]
    sim = S.SceneSim(units, {e[0]: stand_shoot() for e in HIS})
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI attacker")
    logs = []
    GF.new_battle(DB, logs.append, None)
    cmd = G2.Commander(G2.NoBackend(), DB, S.GAME_DIR, logs.append, G2.NullDiag())
    cmd.level = "easy"
    seq, r = 1000, {"contact": None, "adv": None, "d0": None, "still": 0, "mixed": 0, "parts_seen": 0}
    run = 0
    for k in range(ticks):
        if k == late_at:
            for a in LATE:
                u = S.unit(*a)
                u.gone, u.fired, u.general, u.withdrawn, u.angle, u.lost_at = False, False, a[1] == GEN, None, None, []
                sim.units[u.id] = u
        sim.step()
        st = X.parse_state(sim.state_text())
        lines = cmd.tick(st) or []
        if lines:
            seq += 1
            sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
        tac = cmd.tac
        blk = [sim.units[u] for u in BLOCK]
        foot = [e for e in sim.live("E") if e.kind != "cav"]
        dmin = min(math.dist(b.pos(), e.pos()) for b in blk for e in foot)
        if r["adv"] is None and tac.phase == "advance":
            r["adv"], r["d0"] = sim.tick, dmin
        if r["contact"] is None and dmin <= T.CONTACT:
            r["contact"] = sim.tick
        if r["contact"] is None:
            run = run + 1 if any(b.under_fire and not b.moving for b in blk) else 0
            r["still"] = max(r["still"], run)
        pm = G.parts(tac, st)
        if pm and any(v != "main" for v in pm.values()):
            r["parts_seen"] += 1
            for cs in CSW.mems(tac):
                pk = cs.get("pk")
                if pk and st["tick"] - pk.get("t", -99) <= 1 and len({pm.get(x, "main") for x in pk["ids"]}) > 1:
                    r["mixed"] += 1
    m = cmd.tac.arb0
    r["riders"] = sum(n for u, n in m.mflips.items() if m.kind.get(u) != "foot")
    r["a19"] = m.mflips.get("A1.9", 0)
    r["logs"] = logs
    return r


print("--- A. the session replay: the main block reaches him (owner 18.12.: no freeze close to him)")
r_on = replay()
with off((G, "GATHER1B_ON"), (BA, "BA1_HOLD_ON")):
    r_old = replay()   # GT-ATT-1812 off: the session's causes (late part in the block, BA1 dropped its attack)
with off((CSW, "CS1_PARTS_ON"), (G, "GATHER1P_ON")):
    r_mix = replay()   # GT-ATT-1812b rider packs off: one pack of both parts as in the session
with off((SO, "SO1F_ON")):
    r_nof = replay()   # SO1F off (the fire rule alone)
walk = float(DB.get(HOP).get("speed_walk") or 1.0)
bound = r_on["adv"] + r_on["d0"] / walk + SO.SO1_STAND_S + SO.SO1F_MARGIN_S
print("      time to contact: on %s s (phase advance at %s, %.0f m, bound %.0f s); SO1F off: %s; GT-ATT-1812 off: %s" % (
    r_on["contact"], r_on["adv"], r_on["d0"], bound, r_nof["contact"], r_old["contact"]))
check("A1 replay of the session (15:22:54, the late part 600 m beside): the block reaches his line within "
      "d0 / walk + SO1_STAND_S + SO1F_MARGIN_S after the advance starts",
      r_on["contact"] is not None and r_on["contact"] <= bound, (r_on["contact"], bound))
check("A2 the same replay with GT-ATT-1812 off (late hoplites in the block, BA1 drops its attack): no contact in 300 s "
      "(the session's freeze, the block stopped about 60 m short)", r_old["contact"] is None, r_old["contact"])
check("A3 no block member stood still under his fire without contact longer than SO1_STAND_S + SO1F_MARGIN_S",
      r_on["still"] <= SO.SO1_STAND_S + SO.SO1F_MARGIN_S, r_on["still"])
print("      rider move flips: parts on %d (A1.9 %d), one mixed pack %d (A1.9 %d)" % (
    r_on["riders"], r_on["a19"], r_mix["riders"], r_mix["a19"]))
check("A4 rider packs per army part: the replay logs one pack per part, no pack ever mixes a main and a late rider",
      has(r_on["logs"], "CS1: one rider pack per army part") and r_on["parts_seen"] > 0 and r_on["mixed"] == 0,
      (r_on["parts_seen"], r_on["mixed"]))
check("A5 flips (session: A1.9 between (-96, 45) and (365, -71), ARB0 277 move flips): rider move flips at most half of "
      "the mixed pack's, A1.9 at most 3", r_on["riders"] * 2 <= r_mix["riders"] and r_on["a19"] <= 3
      and r_on["a19"] < r_mix["a19"], (r_on["riders"], r_mix["riders"], r_on["a19"], r_mix["a19"]))


# ------------------------------------------------------------------ helpers for the unit and full steps
def unit(uid, typ, x, z, men=160, width=32.0, **kw):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) or role == "general" else "ranged" if T.is_missile(role) else "inf"
    u = {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
         "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
         "ammo": None, "general": uid in ("A1.1", "E1.1"), "width": width, "hidden": False, "under_fire": False,
         "range": None, "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}
    u.update(kw)
    return u


def scene(tick, us, phase="battle"):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "phase": phase}


def tactician(logs, roles, kind=None):
    t = T.Tactician(DB, log=logs.append)
    t.battle = dict(kind or {"kind": "field", "ai": "attacker", "battle_type": "land_normal"})
    t.phase, t.phase_since, t.step_since = "advance", 0, 0
    t.plan = {"intent": "x", "posture": "attack", "anchor": [0.0, -40.0], "face": [0.0, 260.0]}
    t.anchor, t.face, t.front_ref = (0.0, -40.0), (0.0, 260.0), None
    t.roles = dict(roles)
    t.notes, t.tick = {}, 10
    return t


def pkw(t, st, ids):
    """One PKW1 late pass with PR1 off (as test_twai_gtatt1812), poshist as the tactician's observe writes it."""
    for u in st["units"]:
        t.poshist.setdefault(u["id"], []).append((st["tick"], u["x"], u["z"]))
    groups = [{"name": "Line 1", "units": [u for u in ids if u in st["by_id"]], "task": "move", "to": [0.0, -40.0],
               "shape": "line", "face": [0.0, 260.0], "run": False}]
    with off((PRF, "PR1_ON")):
        PW.apply(t, st, groups, t.foes(st))
    return groups


B_HOP = ("A1.2", "A1.3", "A1.4", "A1.5")


def b_us(fire=True, typ=HOP, hidden=False, z=-40.0):
    return [unit(uid, typ, -51 + 34 * i, z, under_fire=fire, hidden=hidden) for i, uid in enumerate(B_HOP)] + \
        [unit("A1.1", GEN, 0, z - 110, 80)]


def b_his(dz=0.0, zc=150.0):
    return [unit("E1.%d" % (7 + i), ARCH, -60 + 40 * i, zc - 40 + dz, 130, 40.0) for i in range(4)] + \
        [unit("E1.%d" % (2 + i), SPEAR, -60 + 40 * i, zc + dz) for i in range(4)]


def b_run(on=True, close=0.5, typ=HOP, ticks=45, fire=True, hidden=False, pre=None, block=True):
    """The line stands at z -40; his foot at 150 closes at `close` m/s while his shooters hit the line (under_fire);
    SO1 runs every tick after one PKW1 pass. -> (tactician, logs, first SO1 attack tick or None)."""
    logs = []
    roles = dict({u: "line1" for u in B_HOP}, **{"A1.1": "general"})
    t = tactician(logs, roles)
    first = None
    with off((SO, "SO1F_ON"), value=on):
        for k in range(ticks):
            st = scene(20 + k, b_us(fire, typ, hidden) + b_his(-close * k))
            t.init_men = {u["id"]: u["men"] for u in st["units"]}
            if pre:
                pre(t, st, 20 + k)
            if block:
                pkw(t, st, B_HOP)
            SO.update(t, st, t.foes(st))
            if first is None and any(u in (t.directives or {}) for u in B_HOP):
                first = 20 + k
    return t, logs, first


print("--- B. SO1F: fire on the line is a stand-off reason at once (the general freeze guard)")
WROTE = []
_acl_write = ACL.write


def _spy(tac, uid, src, why, now, until=None):
    WROTE.append((uid, src, why))
    return _acl_write(tac, uid, src, why, now, until)


ACL.write = _spy
try:
    tb1, lb1, fb1 = b_run(True)
finally:
    ACL.write = _acl_write
tb0, lb0, fb0 = b_run(False)
holder = next((u for u in B_HOP if u in (tb1.directives or {})), None)
cl = [w for w in WROTE if w[2] == "SO1 block attack"]
check("B1 the block stands under fire while his foot closes at 0.5 m/s: on, SO1 gives the BA1 block attack within "
      "SO1_STAND_S + SO1F_MARGIN_S (log 'under his missile fire'), the holder's claim is written (class directive, "
      "twai_arbclaim); off: the closing enemy resets the clock, no attack in 45 s",
      fb1 is not None and fb1 - 20 <= SO.SO1_STAND_S + SO.SO1F_MARGIN_S and has(lb1, "SO1:", "under his missile fire")
      and cl == [(holder, "directive", "SO1 block attack")] and fb0 is None, (fb1, fb0, cl, lb1[-3:]))
tb2, lb2, _ = b_run(True, close=0.0, typ=SWORD, block=False, ticks=30)
tb20, lb20, _ = b_run(False, close=0.0, typ=SWORD, block=False, ticks=30)
check("B2 a line without a block under fire before the first clash: on, the stand-off clock runs at once, SO1.fire is "
      "true and CMD6b's whole line 1 advance applies (_all); off: no clock before a clash (as before)",
      SO.fire(tb2) and CL._all(tb2) and (tb2._so1 or {}).get("since") is not None and has(lb2, "SO1: line 1 stand-off")
      and not SO.fire(tb20) and not CL._all(tb20) and (tb20._so1 or {}).get("since") is None,
      (SO.fire(tb2), CL._all(tb2), (tb2._so1 or {}).get("since"), (tb20._so1 or {}).get("since")))


def _fort(t, st, tick):
    t.battle["fort"] = True


def _hope(t, st, tick):
    t.hopeless = True


def _gath(t, st, tick):
    t.__dict__.setdefault("_gather1", {})["ep"] = {"pt": (0.0, -40.0)}


th, lh, fh = b_run(True, hidden=True)
tf, lf, ff = b_run(True, pre=_fort)
tg, lg, fg = b_run(True, pre=_gath)
tq, lq, fq = b_run(True, pre=_hope)
check("B3 hold jobs never count as a freeze: hidden units (an ambush), a fort battle, a given-up battle (GUA1) get no "
      "fire stand-off; while GATHER1 gathers SO1 does not push at all ('GATHER1 gathers the army')",
      fh is None and ff is None and fq is None and fg is None and not has(lh + lf + lq, "under his missile fire")
      and has(lg, "SO1: GATHER1 gathers the army") and (tg._so1 or {}).get("since") is None, (fh, ff, fq, fg))


def _exit(t, st, tick):
    if tick == 20:
        ACL.write(t, "A1.3", "exit", "test exit", tick, until=tick + 200)   # the nearest member leaves (exit job)
        ACL.write(t, "A1.4", "exit", "test exit", tick, until=tick + 200)


te, le, fe = b_run(True, pre=_exit)
he = next((u for u in B_HOP if u in (te.directives or {})), None)


def b_hold(on=True, zc=280.0, ticks=20):
    """The block stands at z -40 under fire, his nearest foot (his crossbows at zc - 40 = 240) 280 m ahead (beyond
    BA1_FRONT_M 250, within SO1_MAX_M 300), his spears 320 m. -> (logs, alive per tick, first attack tick or None)."""
    logs = []
    t = tactician(logs, dict({u: "line1" for u in B_HOP}, **{"A1.1": "general"}))
    alive, first = [], None
    with off((SO, "SO1F_ON"), value=on):
        for k in range(SO.SO1_STAND_S + ticks):
            st = scene(20 + k, b_us(True) + b_his(0.0, zc=zc))
            t.init_men = {u["id"]: u["men"] for u in st["units"]}
            t.directive_groups(st, t.foes(st), set())
            pkw(t, st, B_HOP)
            SO.update(t, st, t.foes(st))
            alive.append(any(u in (t.directives or {}) for u in B_HOP))
            if first is None and alive[-1]:
                first = 20 + k
    return logs, alive, first


lh5, al5, f5 = b_hold(True)
lh50, al50, f50 = b_hold(False)
check("B5 his foot 280 m ahead (beyond BA1_FRONT_M 250, within SO1_MAX_M 300), the block under fire: on, SO1's attack "
      "comes within SO1_STAND_S + SO1F_MARGIN_S and BA1 holds it (the stand-off sees as far as SO1, no 'ignored'); off: "
      "no attack as before (the clock ran without one)",
      f5 is not None and f5 - 20 <= SO.SO1_STAND_S + SO.SO1F_MARGIN_S and al5[-1] and sum(al5) >= 15
      and not has(lh5, "ignored") and BA.reach() == SO.SO1_MAX_M and f50 is None and not any(al50),
      (f5, sum(al5), f50, lh5[-2:]))


def _cmd6b_exit(tac, st, tick):
    if tick == 20:
        for u in ("A1.3", "A1.4"):
            ACL.write(tac, u, "exit", "test exit", tick, until=tick + 200)


del WROTE[:]
ACL.write = _spy
try:
    t6, l6 = None, []
    t6 = tactician(l6, dict({u: "line1" for u in B_HOP}, **{"A1.1": "general"}))
    st6 = scene(20, b_us(True) + b_his(0.0))
    t6.init_men = {u["id"]: u["men"] for u in st6["units"]}
    pkw(t6, st6, B_HOP)
    _cmd6b_exit(t6, st6, 20)
    CL._block(t6, st6, t6.foes(st6), {}, {"line1": {"stance": {"centre": "advance"}},
                                          "sec": {u: "centre" for u in B_HOP}}, 20)
finally:
    ACL.write = _acl_write
h6 = next((u for u in B_HOP if u in (t6.directives or {})), None)
check("B4 the best order wins, safety first: members under a live exit claim get no SO1 block directive (the holder is "
      "another member, twai_arbclaim.may_take, BA1 safety); CMD6b's block attack (its whole line advance now also runs "
      "under fire) too, its holder's claim 'CMD6b block attack' (class directive) is written",
      fe is not None and he in ("A1.2", "A1.5") and h6 in ("A1.2", "A1.5")
      and (h6, "directive", "CMD6b block attack") in WROTE, (fe, he, h6, WROTE[-2:]))

print("--- C. GATHER1P: one rider pack per army part until it joined")
C_MAIN = [unit("A1.1", GEN, 0, -150, 80)] + [unit(u, HOP, -51 + 34 * i, -40) for i, u in enumerate(B_HOP)] + \
    [unit("A1.%d" % (6 + i), ARCH, -40 + 40 * i, -70, 130, 78.0) for i in range(3)] + \
    [unit("A1.9", CAV, -160, -50, 80), unit("A1.10", CAV, 160, -50, 80)]
C_LATE_FOOT = ("A1.19", "A1.20", "A1.22", "A1.23")
C_RID = ("A1.29", "A1.30")


def c_late(dx=0.0, dz=0.0, rid=None, foot_to=None):
    us = [unit(u, HOP, 600 + 34 * i + dx, -450 + dz) for i, u in enumerate(C_LATE_FOOT)]
    us += [unit(u, CAV, 520 + 40 * i + dx, -420 + dz, 80) for i, u in enumerate(C_RID)]
    for u in us:
        if rid and u["id"] in rid:
            u["x"], u["z"] = rid[u["id"]]
        if foot_to and u["id"] in foot_to:
            u["x"], u["z"] = foot_to[u["id"]]
    return us


def c_tac():
    logs = []
    roles = dict({u: "line1" for u in B_HOP + C_LATE_FOOT}, **{"A1.1": "general", "A1.6": "missile", "A1.7": "missile",
                 "A1.8": "missile", "A1.9": "hammer_left", "A1.10": "hammer_right", "A1.29": "hammer_left",
                 "A1.30": "hammer_right"})
    t = tactician(logs, roles)
    st0 = scene(10, C_MAIN + b_his(0.0, 300.0))
    t.init_men = {u["id"]: u["men"] for u in st0["units"]}
    G.update(t, st0)
    return t, logs


tc, lc = c_tac()
stc = scene(20, C_MAIN + c_late() + b_his(0.0, 300.0))
pmc, rpc = G.parts(tc, stc), G.rider_parts(tc, stc)
check("C1 a late part 600 m beside the main army: its foot and riders are one part 'late:A1.19', the main army is "
      "'main', CS1 runs one pack per part (rider_parts: 2 parts)",
      pmc.get("A1.29") == pmc.get("A1.19") == "late:A1.19" and pmc.get("A1.9") == "main" and rpc and len(rpc) == 2,
      (pmc.get("A1.29"), pmc.get("A1.19"), sorted(rpc or ())))
st21 = scene(21, C_MAIN + c_late(rid={"A1.29": (40.0, -60.0)}) + b_his(0.0, 300.0))
pm21 = G.parts(tc, st21)
check("C2 a late rider sent across to 60 m from the main foot joins by the GATHER1b latch, but its part has not "
      "joined: it stays in its part's pack (no self-fulfilling merge)",
      "A1.29" in (tc._gather1.get("joined") or ()) and pm21.get("A1.29") == "late:A1.19", pm21.get("A1.29"))
near = {u: (120.0 + 34 * i, -60.0) for i, u in enumerate(C_LATE_FOOT[:2])}
st22 = scene(22, C_MAIN + c_late(foot_to=near) + b_his(0.0, 300.0))
pm22, rp22 = G.parts(tc, st22), G.rider_parts(tc, st22)
check("C3 half of the late foot comes within GATHER1B_JOIN_M of the main foot: the part joined (logged once), its riders "
      "are main pack riders again, CS1 runs one pack (rider_parts None)",
      pm22.get("A1.30") == "main" and pm22.get("A1.19") == "main" and rp22 is None
      and has(lc, "GATHER1P: the part", "joined the main army"), (pm22.get("A1.30"), rp22))
tc2, lc2 = c_tac()
stc2 = scene(20, C_MAIN + c_late() + b_his(0.0, 300.0))
used = set()
kept, pg = G.part_hammers(tc2, stc2, "hammer_left", -1, [stc2["by_id"]["A1.9"], stc2["by_id"]["A1.29"]], used)
lf_c = (sum(600 + 34 * i for i in range(4)) / 4.0, -450.0)
w = pg[0]["to"] if pg else None
check("C4 the hammer wait of a late part's rider lies beside its own part (not at the main army's wing), the main "
      "rider keeps the main hammer group ('GATHER1P: ... wait beside their own part')",
      [u["id"] for u in kept] == ["A1.9"] and len(pg) == 1 and pg[0]["units"] == ["A1.29"] and "A1.29" in used
      and math.dist(w, lf_c) < 200 and math.dist(w, (0.0, -40.0)) > 400 and has(lc2, "GATHER1P:", "wait beside"),
      (kept, pg))
with off((G, "GATHER1P_ON")):
    tc3, _ = c_tac()
    stc3 = scene(20, C_MAIN + c_late() + b_his(0.0, 300.0))
    k3, pg3 = G.part_hammers(tc3, stc3, "hammer_left", -1, [stc3["by_id"]["A1.29"]], set())
    off_ok = G.parts(tc3, stc3) == {} and G.rider_parts(tc3, stc3) is None and len(k3) == 1 and not pg3
check("C5 GATHER1P_ON off: no parts, one pack, the hammer wait as before", off_ok)

st23 = scene(23, C_MAIN + c_late(foot_to=near) + [unit("A1.50", HOP, 610, -440), unit("A1.51", HOP, 644, -440),
                                                   unit("A1.52", CAV, 560, -420, 80)] + b_his(0.0, 300.0))
pm23, rp23 = G.parts(tc, st23), G.rider_parts(tc, st23)
check("C6 a second wave arrives at the first part's spot after that part joined: it is a new part (late:A1.50), not "
      "main; CS1 runs one pack per part again", pm23.get("A1.52") == pm23.get("A1.50") == "late:A1.50"
      and pm23.get("A1.19") == "main" and rp23 is not None and len(rp23) == 2, (pm23.get("A1.52"), sorted(rp23 or ())))
tc7, lc7 = c_tac()
st7 = scene(20, C_MAIN + [unit("A1.60", CAV, 600, -450, 80), unit("A1.61", CAV, 640, -450, 80)] + b_his(0.0, 300.0))
pm7 = G.parts(tc7, st7)
tc8, lc8 = c_tac()
st8 = scene(20, C_MAIN + [dict(u, routing=True) if u["id"] in C_LATE_FOOT else u for u in c_late()] + b_his(0.0, 300.0))
pm8 = G.parts(tc8, st8)
check("C7 a late part without live foot (riders only, or its foot routs) has nothing to wait beside: its riders are "
      "in the main pack at once ('has no foot (left)')", pm7.get("A1.60") == "main" and pm8.get("A1.29") == "main"
      and has(lc7, "GATHER1P: the part", "has no foot") and has(lc8, "has no foot"), (pm7.get("A1.60"), pm8.get("A1.29")))

print("--- D. REAR1W: the rear threshold by the part's share of the own army value")
D_HIS = [dict(unit("E1.%d" % (2 + i), HOP, -60 + 40 * i, 200), bearing=180.0) for i in range(4)] + \
    [dict(unit("E1.%d" % (7 + i), ARCH, -90 + 60 * i, 180, 130, 40.0), bearing=180.0) for i in range(4)]
D_MAIN = [unit("A1.1", GEN, 0, -150, 80)] + [unit("A1.%d" % (2 + i), HOP, -100 + 34 * i, -40) for i in range(6)]


def d_arr(n, a, R=650.0):
    """n hoplites in a column along the ray from his centre at angle a (deg) from his facing (south): one angle."""
    ec = (0.0, 190.0)
    dx, dz = math.sin(math.radians(a)), -math.cos(math.radians(a))
    return [unit("A1.%d" % (40 + i), HOP, ec[0] + dx * (R + 30 * i), ec[1] + dz * (R + 30 * i)) for i in range(n)]


def d_run(n, a, ticks=3):
    logs = []
    t = tactician(logs, {"A1.1": "general"})
    for k in range(ticks):
        us = D_MAIN + D_HIS + (d_arr(n, a) if k >= 2 else [])
        st = scene(10 + k, us)
        t.init_men = {u["id"]: u["men"] for u in us}
        G.update(t, st)
        RA.groups(t, st, t.foes(st), set())
    g = next((g for k, g in sorted((t.__dict__.get("_rear1") or {}).get("grp", {}).items()) if k != "main"), None)
    return (g or {}).get("cls"), logs, t


own_d = D_MAIN + d_arr(1, 95)
sh = {n: RA.rear_deg(tactician([], {}), D_MAIN + d_arr(n, 95), {"A1.%d" % (40 + i) for i in range(n)}) for n in (1, 3, 9)}
check("D1 rear_deg: a small part (share under 0.25) 90 deg, a middle part 100 deg, a big part (over 0.5) 110 deg",
      sh[1][0] == 90.0 and sh[1][1] < 0.25 and sh[3][0] == 100.0 and 0.25 <= sh[3][1] <= 0.5 and sh[9][0] == 110.0
      and sh[9][1] > 0.5, {k: (v[0], round(v[1], 2)) for k, v in sh.items()})
b1 = RA.rear_deg(tactician([], {}), D_MAIN[1:3] + d_arr(1, 95)[:1] + [unit("A1.60", HOP, 0, 0)],
                 {"A1.40"})   # 1 of 4 equal units: share 0.25
b2 = RA.rear_deg(tactician([], {}), D_MAIN[1:3] + d_arr(2, 95), {"A1.40", "A1.41"})   # 2 of 4: share 0.5
check("D2 the borders: a share of exactly 0.25 and exactly 0.5 both give 100 deg", b1[0] == 100.0 and b2[0] == 100.0
      and abs(b1[1] - 0.25) < 1e-6 and abs(b2[1] - 0.5) < 1e-6, (b1, b2))
mat = {(n, a): d_run(n, a)[0] for n in (1, 3, 9) for a in (95, 105)}
want = {(1, 95): "rear", (1, 105): "rear", (3, 95): "flank", (3, 105): "rear", (9, 95): "flank", (9, 105): "flank"}
check("D3 the matrix (full REAR1 classify): small part rear at 95 and 105 deg, middle part flank at 95 / rear at 105, big "
      "part flank at 95 and 105 (it strikes alone only clearly behind him)", mat == want, mat)
with off((RA, "REAR1W_ON")):
    mat0 = {(n, a): d_run(n, a)[0] for n in (1, 9) for a in (95, 105)}
check("D4 REAR1W_ON off: the fixed 100 deg for every part (95 flank, 105 rear)",
      mat0 == {(1, 95): "flank", (1, 105): "rear", (9, 95): "flank", (9, 105): "rear"}, mat0)
_, ld5, _ = d_run(3, 105)
check("D5 the 'REAR1 angle:' line names the share and the threshold ('(share 0.33, rear from 100 deg)'); the flank "
      "threshold stays REAR1_FLANK_DEG 45", has(ld5, "REAR1 angle:", "share 0.", "rear from 100 deg")
      and RA.REAR1_FLANK_DEG == 45.0 and RA._cls(50.0, 110.0) == "flank" and RA._cls(40.0, 90.0) == "front", ld5[-2:])


# ------------------------------------------------------------------ the mini field run (Tactician.step, Executor, mover)
def frun(own, his, roles, ticks=240, late=(), late_at=12, kind=None, fire_m=150.0, foot_ids=None, anchor=None):
    """Tactician.step with the executor; own units walk to their orders (foot: json walk x UF.speed_k, riders 4 m/s),
    stop at CONTACT of an attack target; his units stand; an own unit within fire_m of his live shooter is under_fire.
    -> dict: tactician, logs, contact tick (a unit of foot_ids within CONTACT of his foot), the longest stand of the line
    foot_ids under fire without contact (its mean depth gains under 0.2 m a tick), per tick the drivers (GATHER1 active, SO1/BA1 directive, REAR1 kinds) and the
    line spread along fwd."""
    logs = []
    t = tactician(logs, roles, kind)
    if anchor:
        t.anchor, t.face = anchor, (anchor[0], anchor[1] + 300.0)
        t.plan["anchor"] = list(anchor)
    pos = {u["id"]: (u["x"], u["z"]) for u in list(own) + list(late)}
    typ = {u["id"]: u["type"] for u in list(own) + list(late)}
    ex = X.Executor()
    t.init_men = {}
    foot_ids = foot_ids or [u["id"] for u in own if u["kind"] == "inf"]
    shoot = [e for e in his if e["kind"] == "ranged"]
    efoot = [e for e in his if e["kind"] != "cav"]
    r = {"contact": None, "still": 0, "drv": [], "spread": [], "shield": set()}
    run, last = 0, {}
    for k in range(ticks):
        tick = 10 + k
        ids = [u["id"] for u in own] + ([u["id"] for u in late] if tick >= 10 + late_at else [])
        us = []
        for uid in ids:
            x, z = pos[uid]
            fire = any(math.dist((x, z), (e["x"], e["z"])) <= fire_m for e in shoot)
            moving = last.get(uid, (x, z)) != (x, z)
            us.append(unit(uid, typ[uid], x, z, under_fire=fire, moving=moving))
        last = dict(pos)
        st = scene(tick, us + [dict(e) for e in his])
        t.init_men.update({u["id"]: u["men"] for u in st["units"] if u["id"] not in t.init_men})
        plan, _ = t.step(st, ex.status)
        if plan:
            ex.set_plan(plan, st)
        o = ex.step(st)
        for uid, v in o.items():
            if uid[0] != "A" or uid not in pos or not v or v[0] not in ("move", "attack"):
                continue
            x, z = pos[uid]
            e = st["by_id"].get(v[1]) if v[0] == "attack" else None
            tx, tz = (e["x"], e["z"]) if e else (v[1], v[2]) if v[0] == "move" else (x, z)
            d = math.hypot(tx - x, tz - z)
            u = st["by_id"][uid]
            if T.is_cav(DB.role_of(u)) or DB.role_of(u) == "general":
                sp = 4.0
            else:
                sp = float(DB.get(u["type"]).get("speed_walk") or 1.0) * UF.speed_k(t, u)
            stop = T.CONTACT * 0.8 if e else 0.0
            if d > stop + 0.1:
                step = min(d - stop, sp)
                pos[uid] = (x + (tx - x) / d * step, z + (tz - z) / d * step)
        prev_z = sum(u["z"] for u in (st["by_id"][x] for x in foot_ids if x in st["by_id"])) / max(1, len(foot_ids))
        fu = [dict(st["by_id"][x], x=pos[x][0], z=pos[x][1]) for x in foot_ids if x in st["by_id"]]
        dmin = min((math.dist((u["x"], u["z"]), (e["x"], e["z"])) for u in fu for e in efoot), default=1e9)
        if r["contact"] is None and dmin <= T.CONTACT:
            r["contact"] = tick
        mz = sum(u["z"] for u in fu) / max(1, len(fu))
        if r["contact"] is None:   # the line stands: under fire and its mean depth gains under 0.2 m in the tick
            run = run + 1 if any(u["under_fire"] for u in fu) and mz - prev_z < 0.2 else 0
            r["still"] = max(r["still"], run)
            if dmin > CO.CO2_LANE_M + 30:
                zs = [pos[x][1] for x in foot_ids if x in pos]
                r["spread"].append(max(zs) - min(zs))
        r["shield"] |= {x for x, kk in (t.ability_on or {}).items() if kk in UF.UF2_MOBILE and x in pos}
        dirs = {x: str((d[0] or {}).get("why") or "") for x, d in (t.directives or {}).items()}
        so = any(("SO1" in w or "CMD6b" in w or "DA1" in w or "REAR1" in w) for x, w in dirs.items() if x in foot_ids)
        rk = tuple(sorted((x, kk) for x, kk in ((t.__dict__.get("_rear1") or {}).get("kind") or {}).items()))
        r["drv"].append((tick, bool(G.active(t)), so, rk))
    r["t"], r["logs"] = t, logs
    return r


def flipflops(drv, win=None):
    """Changes A -> B -> A of one driver (GATHER1 active, SO1 push, a unit's REAR1 kind) within win (REAR1_TURN_S)."""
    win = win or RA.REAR1_TURN_S
    out = []
    for i in (1, 2):
        ch = [(drv[j][0], drv[j][i]) for j in range(1, len(drv)) if drv[j][i] != drv[j - 1][i]]
        out += [(a, b) for a, b in zip(ch, ch[1:]) if b[0] - a[0] < win]
    kinds = {}
    for tick, _g, _s, rk in drv:
        for uid, kk in rk:
            h = kinds.setdefault(uid, [])
            if not h or h[-1][1] != kk:
                h.append((tick, kk))
    for uid, h in kinds.items():
        out += [(uid, a, b) for a, b in zip(h[1:], h[2:]) if b[0] - a[0] < win]
    return out


print("--- E. UF2b: shield wall on while advancing under fire, the line stays one line")
E_OWN = [unit("A1.1", GEN, 0, -120, 80), unit("A1.2", SWORD, -60, 0), unit("A1.3", SHW_SPEAR, -20, 0),
         unit("A1.4", SHW_SWORD, 20, 0), unit("A1.5", SWORD, 60, 0)]
E_HIS = [unit("E1.%d" % (7 + i), ARCH, -60 + 40 * i, 200, 130, 40.0) for i in range(4)] + \
    [unit("E1.%d" % (2 + i), SWORD, -60 + 40 * i, 240) for i in range(4)] + [unit("E1.1", GEN, 0, 330, 40)]
E_ROLES = dict({u: "line1" for u in ("A1.2", "A1.3", "A1.4", "A1.5")}, **{"A1.1": "general"})
E_LINE = ["A1.2", "A1.3", "A1.4", "A1.5"]
re1 = frun(E_OWN, E_HIS, E_ROLES, ticks=260, foot_ids=E_LINE, anchor=(0.0, 0.0))
with off((UF, "UF2B_ON")):
    re0 = frun(E_OWN, E_HIS, E_ROLES, ticks=260, foot_ids=E_LINE, anchor=(0.0, 0.0))
slow = min(float(DB.get(x).get("speed_walk") or 1.0) for x in (SWORD, SHW_SPEAR, SHW_SWORD))
tol = CO.CO1_AHEAD_S * slow + 5.0
print("      line spread before the last %d m: on max %.0f m, off max %.0f m (tolerance %.0f m); contact on %s, off %s" % (
    CO.CO2_LANE_M + 30, max(re1["spread"] or [0]), max(re0["spread"] or [0]), tol, re1["contact"], re0["contact"]))
t_e = tactician([], E_ROLES)
u_sw = unit("A1.3", SHW_SPEAR, 0, 0, under_fire=True)
st_e = scene(50, [u_sw, unit("E1.7", ARCH, 0, 100, 130, 40.0)])   # UF2c: within the last 120 m
g_att = {"name": "Line 1", "units": ["A1.3"], "task": "attack", "target": "E1.7"}
on_att = [x for x in t_e.abilities(st_e, [g_att], t_e.foes(st_e)) if "A1.3,ability" in x]
with off((UF, "UF2B_ON"), (UFC, "UF2C_ON")):   # UF2c off too: UF2c decides the attack walk itself
    t_e0 = tactician([], E_ROLES)
    off_att = [x for x in t_e0.abilities(st_e, [g_att], t_e0.foes(st_e)) if "A1.3,ability" in x]
t_e2 = tactician([], E_ROLES)
st_e2 = scene(50, [u_sw, unit("E1.7", SWORD, 0, 40)])
near_att = [x for x in t_e2.abilities(st_e2, [g_att], t_e2.foes(st_e2)) if "A1.3,ability" in x]
check("E1 a shield wall unit under fire on an attack walk (his shooters 100 m away): the mobile shield wall goes on "
      "(UF2b, UF2c: the last 120 m), within 40 m of his foot it stays off (the charge goes without it); UF2b and UF2c "
      "off: no shield on an attack task",
      on_att == ["o=A1.3,ability,form_shield_wall"] and not near_att and not off_att, (on_att, near_att, off_att))
t_k = tactician([], E_ROLES)
t_k.ability_on["A1.3"] = "form_shield_wall"
check("E2 the line pacers count its speed: UF.speed_k from the ability data (stat_speed mult, test data 0.5), CO1's "
      "main army walk and PKW2's block walk use it", 0.1 <= UF.speed_k(t_k, u_sw) < 1.0
      and abs(CO._walk(t_k, u_sw) - float(DB.get(SHW_SPEAR)["speed_walk"]) * UF.speed_k(t_k, u_sw)) < 1e-9
      and abs(__import__("twai_marchline").walk_speed(t_k, u_sw) - CO._walk(t_k, u_sw)) < 1e-9, UF.speed_k(t_k, u_sw))
check("E3 full step, line 1 of two swordsmen and two shield wall units under his fire: the shield walls are on during "
      "the advance, the line keeps CO1's lead (spread within CO1_AHEAD_S x walk + 5 m until the last 90 m) and reaches "
      "him", re1["shield"] >= {"A1.3", "A1.4"} and re1["spread"] and max(re1["spread"]) <= tol
      and re1["contact"] is not None, (sorted(re1["shield"]), max(re1["spread"] or [0]), re1["contact"]))
check("E4 the line under fire never stands still longer than SO1_STAND_S + SO1F_MARGIN_S (with the slow shield walls)",
      re1["still"] <= SO.SO1_STAND_S + SO.SO1F_MARGIN_S, re1["still"])

print("--- F. rule order (coordinator 18.12.): REAR1 strike, else GATHER1, else the main army fights")
F_OWN = [unit("A1.1", GEN, 0, -150, 80)] + [unit(u, HOP, -51 + 34 * i, -40) for i, u in enumerate(B_HOP)] + \
    [unit("A1.%d" % (6 + i), ARCH, -40 + 40 * i, -70, 130, 78.0) for i in range(3)] + \
    [unit("A1.9", CAV, -160, -50, 80), unit("A1.10", CAV, 160, -50, 80)]
F_ROLES = dict({u: "line1" for u in B_HOP}, **{"A1.1": "general", "A1.6": "missile", "A1.7": "missile",
               "A1.8": "missile", "A1.9": "hammer_left", "A1.10": "hammer_right"})


def f_his(zc):
    return [unit("E1.%d" % (7 + i), ARCH, -90 + 60 * i, zc - 40, 130, 40.0) for i in range(4)] + \
        [unit("E1.%d" % (2 + i), SPEAR, -60 + 40 * i, zc) for i in range(4)] + [unit("E1.1", GEN, 0, zc + 80, 40)]


def f_late(x, z):
    return [unit("A1.%d" % (19 + i), HOP, x + 34 * i, z) for i in range(4)] + [unit("A1.29", CAV, x - 60, z + 20, 80)]


rf1 = frun(F_OWN, f_his(200.0), F_ROLES, ticks=260, late=f_late(0.0, 760.0), foot_ids=list(B_HOP))
k1 = (rf1["t"].__dict__.get("_rear1") or {}).get("kind") or {}
g29 = next((g.get("name") for g in (rf1["t"].last_groups or []) if "A1.29" in (g.get("units") or ())), "")
print("      F1: the late rider A1.29 at the end: %s (REAR1 kind %s)" % (g29, k1.get("A1.29")))
check("F1 case 1, REAR1: a late part arrives behind him (180 deg): REAR1 strikes his rear (its rider A1.29 in a REAR1 "
      "group, no part pack or part wait), GATHER1 never gathers it, the main army attacks and reaches him, never standing under fire over SO1_STAND_S + SO1F_MARGIN_S",
      k1.get("A1.19") == "rear" and not any(d[1] for d in rf1["drv"]) and rf1["contact"] is not None
      and k1.get("A1.29") == "rear" and str(g29).startswith("REAR1") and "(part" not in str(g29)
      and rf1["still"] <= SO.SO1_STAND_S + SO.SO1F_MARGIN_S, (k1.get("A1.19"), rf1["contact"], rf1["still"]))
rf2 = frun(F_OWN, f_his(1500.0), F_ROLES, ticks=120, late=f_late(700.0, -60.0), foot_ids=list(B_HOP))
gl = [x for x in rf2["logs"] if x.startswith("GATHER1:")]
check("F2 case 2, GATHER1: his army 1500 m away, the late part 700 m beside: GATHER1 gathers (both parts meet), SO1 does "
      "not push while it runs, no SO1 directive, the main army never stands under fire",
      any(d[1] for d in rf2["drv"]) and not any(d[1] and d[2] for d in rf2["drv"]) and rf2["still"] == 0, gl[:3])
rf3 = frun(F_OWN, f_his(200.0), F_ROLES, ticks=260, late=f_late(700.0, -60.0), foot_ids=list(B_HOP))
gl3 = [x for x in rf3["logs"] if x.startswith("GATHER1:")]
check("F3 case 3, the gate fails (his army 240 m away): no gather, the main army fights (SO1/BA1) and reaches him, the "
      "late riders keep their own group until the join (GATHER1P), never standing under fire over the bound",
      not any(d[1] for d in rf3["drv"]) and has(gl3, "no gather") and rf3["contact"] is not None
      and rf3["still"] <= SO.SO1_STAND_S + SO.SO1F_MARGIN_S and has(rf3["logs"], "GATHER1P:"),
      (gl3[:2], rf3["contact"], rf3["still"]))
ff = {n: flipflops(r["drv"]) for n, r in (("F1", rf1), ("F2", rf2), ("F3", rf3))}
check("F4 no order flip-flop between GATHER1, REAR1 and SO1 within REAR1_TURN_S in the three cases (a driver that "
      "changes back within 10 s)", not any(ff.values()), ff)

print("RESULT gtatt1812b: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", N[0], len(fails)))
raise SystemExit(len(fails))
