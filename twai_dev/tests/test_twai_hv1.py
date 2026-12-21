"""test_twai_hv1.py - HV1: heavy, slow foot does not walk long street detours in the siege attack (twai_heavyfoot.py).
Session 20261116_175936: A1.14 walked 604 m over 12 street knots, A1.2 545 m, A1.11 346 m. Checks: heavy / light /
cavalry / crews, the detour rule, direct attack, reserve spot, relief when tired or weak, no log spam, error safety,
and the street net scene of test_twai_rt (greek_port_a) with the switch off (hook not reached) and on.
Needs the maps (twai_karten) and twai_units.json. Run: python twai_dev\\tests\\test_twai_hv1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys
import types

import twai_heavyfoot as HV
import twai_paths as P
import twai_siege as SG
import twai_stadt as S
import twai_streets as STR
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = next((p for p in (P.data_path(GAME, "twai_units.json"), os.path.join(MOD_CODE, "twai_units.json"))
              if os.path.exists(p)), None)
if not UNITS or not os.path.isdir(KARTEN):
    print("SKIP  (no twai_units.json or no twai_karten)")
    sys.exit(0)
DB = T.UnitDB(UNITS)
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


HEAVY, MID, LIGHT, PIKE = "Rom_Triarii", "Rom_Hastati", "Rom_Plebs", "Gre_Hoplites"
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}


def un(uid, typ, x, z, men=150, kind="inf"):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.4, "bearing": 0.0, "general": uid == "A1.1"}


def mkst(units, tick, buildings=None):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": buildings or {},
          "vehicles": {}, "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


class Fat:
    def __init__(self, lv):
        self.lv = lv

    def level(self, uid, default=None):
        return self.lv.get(uid, default)


def env(units, fat=None, init=None):
    """A tactician without a town (spot not checked against the street net), a fake street net and a fake siege."""
    logs = []
    tac = T.Tactician(DB, log=logs.append)
    tac.city = None
    tac.fatigue = Fat(fat or {})
    tac.init_men = dict(init or {})
    sa = types.SimpleNamespace(tac=tac, jobs={}, kinds={})
    sp = types.SimpleNamespace()
    return tac, sa, sp, logs


def veto(sp, sa, units, uid, length, tick=10):
    st = mkst(units, tick)
    live = [u for u in st["units"] if u["side"] == "E"]
    groups = []
    r = HV.veto(sp, sa, st, st["by_id"][uid], length, live, lambda g, why: groups.append(g), ())
    return r, groups


# ---------------------------------------------------------------- 1. which units
print("--- 1. heavy and slow, light, cavalry, crews")
tac, sa, sp, L = env([])
check("switch constant HEAVYFOOT_ON in twai_heavyfoot.py (on since 16.11. for the owner's game test)",
      "HEAVYFOOT_ON = " in open(os.path.join(MOD_CODE, "twai_heavyfoot.py"), encoding="utf-8").read())
check("Triarii (pike, run %.1f) and Principes (run %.1f) are heavy and slow" % (
      DB.get(HEAVY)["speed_run"], DB.get("Rom_Principes")["speed_run"]),
      HV.is_heavy_slow(tac, un("A1.2", HEAVY, 0, 0)) and HV.is_heavy_slow(tac, un("A1.3", "Rom_Principes", 0, 0)))
check("Hastati (run %.1f) are not heavy: they keep the street ways (owner 16.11., limit 3.0)" % DB.get(MID)["speed_run"],
      not HV.is_heavy_slow(tac, un("A1.4", MID, 0, 0)))
check("light foot (Plebs, run %.1f) is not" % DB.get(LIGHT)["speed_run"], not HV.is_heavy_slow(tac, un("A1.5", LIGHT, 0, 0)))
check("cavalry, the general and ranged foot are not",
      not HV.is_heavy_slow(tac, un("A1.6", "Rom_Equites", 0, 0, kind="cav"))
      and not HV.is_heavy_slow(tac, un("A1.1", "Rom_General", 0, 0, kind="cav"))
      and not HV.is_heavy_slow(tac, un("A1.7", "Rom_Accensi_Mod", 0, 0, kind="ranged")))
check("detour rule: 604 m with the enemy 60 m away is long; 120 m is short; 300 m with the enemy 200 m away is not a detour",
      HV.long_detour(604, 60) and not HV.long_detour(120, 30) and not HV.long_detour(300, 200))

# ---------------------------------------------------------------- 2. what it does instead
print("--- 2. refused way: reserve spot, direct attack, relief")
FIGHT = [un("A1.3", HEAVY, 0, 80), un("E1.1", PIKE, 0, 100)]          # own A1.3 fights E1.1 (20 m)
U = [un("A1.2", HEAVY, 0, 0)] + FIGHT
tac, sa, sp, L = env(U)
r, g = veto(sp, sa, U, "A1.2", 604)
check("heavy unit + 604 m / 12 knots way: refused, reserve 30 m behind A1.3 (away from E1.1) at (0, 110 -> 50)",
      r and len(g) == 1 and g[0]["name"] == "Reserve A1.2" and g[0]["task"] == "move"
      and abs(g[0]["to"][0]) < 0.5 and abs(g[0]["to"][1] - 50.0) < 0.5 and not g[0]["waypoints"], g)
check("the log line starts with 'Siege attack: HV1:' and names the way and the unit in front",
      len(L) == 1 and L[0].startswith("Siege attack: HV1: A1.2") and "604 m" in L[0] and "behind A1.3" in L[0], L)
for t in range(11, 16):
    r2, g2 = veto(sp, sa, U, "A1.2", 604, tick=t)
check("no log spam: 5 more ticks give the same order and no new log line", r2 and g2 == g and len(L) == 1, (g2, L))
U1b = [un("A1.2", HEAVY, 0, 52)] + FIGHT
st = mkst(U1b, 16)
cand, cnt, g = {"A1.2": st["by_id"]["A1.2"]}, {}, []
sp.hv["A1.2"]["side"] = ("n", 7)
n = HV.keep(sp, sa, st, cand, [st["by_id"]["E1.1"]], lambda x, why: g.append(x), cnt)
check("keep: the waiting reserve (48 m from the enemy) stays reserve, leaves the candidates, counts on its side",
      n == 1 and not cand and cnt == {("n", 7): 1} and g and g[0]["name"] == "Reserve A1.2" and len(L) == 1, (g, cnt, L))
r, g = veto(sp, sa, U, "A1.2", 120)
check("heavy unit + short way (120 m): the way is kept (no veto, no order)", r is False and not g, g)
U2 = [un("A1.5", LIGHT, 0, 0)] + FIGHT
tac, sa, sp, L = env(U2)
r, g = veto(sp, sa, U2, "A1.5", 604)
U3 = [un("A1.6", "Rom_Equites", 0, 0, kind="cav")] + FIGHT
tac, sa, sp, L3 = env(U3)
r3, g3 = veto(sp, sa, U3, "A1.6", 604)
check("light foot and cavalry + 604 m way: kept (today's street behaviour)",
      r is False and not g and not L and r3 is False and not g3, (g, L, g3))
U4 = [un("A1.2", HEAVY, 0, 60)] + FIGHT
tac, sa, sp, L = env(U4)
r, g = veto(sp, sa, U4, "A1.2", 604)
check("enemy close (40 m): heavy unit attacks it directly", r and g and g[0]["task"] == "attack"
      and g[0]["target"] == "E1.1" and "directly" in L[0], (g, L))
U5 = [un("A1.2", HEAVY, 0, 40)] + FIGHT
tac, sa, sp, L = env(U5, fat={"A1.3": 3.6})
r, g = veto(sp, sa, U5, "A1.2", 604)
check("relief: the unit in front is tired (3.6): the heavy reserve attacks its enemy",
      r and g and g[0]["task"] == "attack" and g[0]["target"] == "E1.1" and "relieves A1.3 (tired 3.6)" in L[0], (g, L))
U6 = [un("A1.2", HEAVY, 0, 40), un("A1.3", HEAVY, 0, 80, men=60), un("E1.1", PIKE, 0, 100)]
tac, sa, sp, L = env(U6, init={"A1.3": 150})
r, g = veto(sp, sa, U6, "A1.2", 604)
check("relief: the unit in front is weak (60 of 150 men): the heavy reserve attacks its enemy",
      r and g and g[0]["target"] == "E1.1" and "weak 60 of 150" in L[0], (g, L))
tac, sa, sp, L = env(U5)
r, g = veto(sp, sa, U5, "A1.2", 604)
check("fresh and strong unit in front: no relief, the heavy unit waits as reserve", r and g[0]["name"] == "Reserve A1.2", g)
U7 = [un("A1.2", HEAVY, 0, 0), un("E1.1", PIKE, 0, 100)]
tac, sa, sp, L = env(U7)
r, g = veto(sp, sa, U7, "A1.2", 604)
check("no own unit fights: the way is refused and the unit keeps the old orders (no HV1 order)",
      r is True and not g and "old orders" in L[0], (g, L))
tac, sa, sp, L = env(U)
sa.kinds = {"A1.2": "ram"}
r, g = veto(sp, sa, U, "A1.2", 604)
sa.kinds, sa.jobs = {}, {"A1.3": {"what": "gate"}}
check("ram crew + 604 m way and a unit with a siege job: untouched (no veto, not heavy)",
      r is False and not g and not HV.is_heavy_slow(tac, un("A1.3", HEAVY, 0, 0), sa), g)
tac, sa, sp, L = env(U)
st = mkst(U, 10)
r = HV.veto(sp, sa, st, st["by_id"]["A1.2"], 604, [{"id": "E1.9"}], lambda g, why: None, ())
check("an error inside HV1 keeps the way round (False) and logs once", r is False and len(L) == 1 and "HV1: error" in L[0], L)

# ---------------------------------------------------------------- 3. the street net (scene of test_twai_rt)
print("--- 3. street net, greek_port_a, West gate block")
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
WG = {g["name"]: g for g in city.gates}["West gate"]
BROKEN = {WG["k"]: {"health": 0.0, "owner": 1.0}}
BLOCK = [(-35, 75), (-30, 68), (-27, 80)]
GEN = [un("A1.1", "Rom_General", -423, 338, 48, kind="cav")]
pikes = [un("E1.%d" % (i + 1), PIKE, x, z) for i, (x, z) in enumerate(BLOCK)]
second = [un("E1.5", PIKE, 150, -56), un("E1.6", PIKE, 146, -40)]
XY = [(-50, 78), (-58, 84), (-70, 88), (-76, 82), (-80, 92), (-84, 96), (-90, 90), (-82, 86), (-92, 84), (-96, 98), (-98, 104)]


def street(types_, on, ticks=(100, 101, 102)):
    """HV1 on against off at the Spread hook alone: the street ways of GQ1c fix g (GQN_ON), which ask HV1 too, are off here
    (test_twai_gq1c_ways.py C5 checks them; moving() below runs with them on)."""
    import twai_gatequeue as GQ
    HV.HEAVYFOOT_ON, GQ.GQN_ON = on, False
    SG.ATT_SPREAD = True
    log = []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    units = GEN + [un("A1.%d" % (i + 2), types_[i], x, z) for i, (x, z) in enumerate(XY)] + pikes + second
    ta.step(mkst(units, 1, BROKEN), {})
    sa = ta.siege_attack
    sa.phase, sa.phase_t = "city", 0
    g = []
    for t in ticks:
        st = mkst(units, t, BROKEN)
        g = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
    HV.HEAVYFOOT_ON, GQ.GQN_ON = False, True
    return sa, g, log


calls = []
real = HV.veto
HV.veto = lambda *a, **k: calls.append(a) or True
ALLH = [HEAVY] * len(XY)
sa0, g0, L0 = street(ALLH, False)
HV.veto = real
check("switch off: the hook is never reached and heavy units go round as before (%d ways, %d HV1 lines)" % (
      len(sa0.spread.plan), sum("HV1" in s for s in L0)),
      not calls and len(sa0.spread.plan) >= 3 and not any("HV1" in s for s in L0), calls[:1])
sa1, g1, L1 = street(ALLH, True)
byn = {x["units"][0]: x for x in g1}
by0 = {x["units"][0]: x for x in g0}
changed = sorted(uid for uid in set(by0) | set(byn) if by0.get(uid) != byn.get(uid))
check("switch on, all heavy: no foot way round; only the units that went round before change (%s), they attack "
      "directly or wait as reserve" % changed,
      not sa1.spread.plan and set(changed) <= set(sa0.spread.plan) and changed
      and all(byn[u]["name"].startswith(("Heavy ", "Reserve ")) for u in changed), (changed, sorted(sa0.spread.plan)))
gate0 = [x["units"][0] for x in g0 if x["name"].startswith("Capture gate")]
gate1 = [x["units"][0] for x in g1 if x["name"].startswith("Capture gate")]
check("switch on: the gate capture on the way round stays (%s / %s) and the general (cavalry) gets the same order"
      % (gate0, gate1), gate0 and gate0 == gate1 and byn.get("A1.1") == {x["units"][0]: x for x in g0}.get("A1.1"))


def moving(types_, t1, tired_at=None):
    """The chain SiegeAttack -> executor; the units walk 2.5 m per tick. tired_at: from this tick A1.3 is tired 3.6."""
    import math
    import twai_exec as X
    HV.HEAVYFOOT_ON, log = True, []
    ta = T.Tactician(DB, log=log.append)
    ta.battle = {"kind": "siege", "ai": "attacker", "text": "BATTLE TYPE SIEGE: you attack the city"}
    ta.city, ta.city_ok, ta.place_fn = city, True, city.place_of
    units = GEN + [un("A1.%d" % (i + 2), types_[i], x, z) for i, (x, z) in enumerate(XY)] + pikes + second
    ta.step(mkst(units, 1, BROKEN), {})
    sa = ta.siege_attack
    sa.phase, sa.phase_t = "city", 0
    ex, hist = X.Executor(), {}
    for tick in range(100, t1):
        if tired_at is not None and tick == tired_at:
            ta.fatigue = Fat({"A1.3": 3.6})
        st = mkst(units, tick, BROKEN)
        g = sa.step(st, [u for u in st["units"] if u["side"] == "E"], set())
        ex.set_plan({"intent": "t", "groups": g}, st)
        orders = ex.step(st)
        for x in g:
            hist.setdefault(x["units"][0], []).append(x["name"].split()[0])
        for u in units:
            o = orders.get(u["id"])
            if u["side"] != "A" or not o or o[0] not in ("move", "attack"):
                continue
            tg = (o[1], o[2]) if o[0] == "move" else (st["by_id"][o[1]]["x"], st["by_id"][o[1]]["z"])
            d = math.hypot(tg[0] - u["x"], tg[1] - u["z"])
            if d > 0.5 and not (o[0] == "attack" and d < 18):
                k = min(2.5, d)
                u["x"] += (tg[0] - u["x"]) / d * k
                u["z"] += (tg[1] - u["z"]) / d * k
    HV.HEAVYFOOT_ON = False
    flips = {uid: sum(1 for a, b in zip(h, h[1:]) if a != b) for uid, h in hist.items()}
    return hist, flips, [s for s in log if "HV1" in s]


hist, flips, hl = moving(ALLH, 180)
res = [uid for uid, h in hist.items() if h[0] == "Reserve"]
check("moving, 80 ticks: the reserve units wait and do not flip between orders (%s), %d HV1 lines" % (res, len(hl)),
      res and all(flips[u] == 0 for u in res) and all(f <= 1 for f in flips.values()) and len(hl) <= 8, (flips, hl))
hist, flips, hl = moving(ALLH, 160, tired_at=130)
rel = [s for s in hl if "relieves A1.3 (tired 3.6)" in s]
check("moving: A1.3 in front gets tired at tick 130, its reserve goes in and attacks A1.3's enemy (%s)" % rel,
      len(rel) == 1 and any(hist[u][-1] == "Heavy" and hist[u][0] == "Reserve" for u in res), (hl, hist))
MIX = [HEAVY] * 5 + [LIGHT] * 6
saA, gA, LA = street(MIX, False)
saB, gB, LB = street(MIX, True)
check("mixed army: light foot keeps its ways round, nothing changes with the switch on (%s)" % sorted(saB.spread.plan),
      sorted(saA.spread.plan) == sorted(saB.spread.plan) and gA == gB and saB.spread.plan
      and all(int(uid.split(".")[1]) >= 7 for uid in saB.spread.plan))

HV.HEAVYFOOT_ON = False
# ---------------------------------------------------------------- 4. fix 01.12. (session 20261201_182202, A1.7)
print("--- 4. fix 01.12.: real way length (no foe-street penalty), flank of a bound enemy")
W = {"L2": 387.0, "es": [{"id": 3, "len": 40.0}, {"id": 8, "len": 30.0}]}
check("metres(): the SN_FOE_COST_M penalty of the way's streets is taken off (387 -> 87 m), others stay",
      abs(HV.metres(W, "L2", {8: 300.0, 99: 300.0}) - 87.0) < 1e-6 and HV.metres(W, "L2", {}) == 387.0
      and HV.metres(W, "L2", None) == 387.0)
check("long_detour(87 m, 80 m) is False, long_detour(387 m, 80 m) is True (the old measure refused A1.7)",
      not HV.long_detour(87.0, 80.0) and HV.long_detour(387.0, 80.0))
check("flank_angle: right behind the own fighter 0 deg, from the side 90 deg, from the rear 180 deg",
      abs(HV.flank_angle((0, -10), (0, 0), (0, -40))) < 1e-6 and abs(HV.flank_angle((0, -10), (0, 0), (40, 0)) - 90) < 1e-6
      and abs(HV.flank_angle((0, -10), (0, 0), (0, 40)) - 180) < 1e-6)
# A1.3 fights E1.1 from the south; heavy A1.2 stands 80 m east of E1.1 (its open flank), the way round is long
UF = [un("A1.2", HEAVY, 80, 100), un("A1.3", MID, 0, 80), un("E1.1", PIKE, 0, 100)]
tac, sa, sp, LF = env(UF)
r, g = veto(sp, sa, UF, "A1.2", 604)
check("A1.2 80 m from E1.1 (bound by A1.3, flank open): attacks E1.1 instead of waiting as reserve (%s)" % (g[:1],),
      r and g and g[0]["task"] == "attack" and g[0]["target"] == "E1.1"
      and any("falls into the flank of E1.1" in x for x in LF), LF)
r, g = veto(sp, sa, UF, "A1.2", 604, tick=11)
check("... the flank job goes on the next tick (mode flank like relief)", r and g and g[0]["target"] == "E1.1", g)
HV.HV_FLANK_ON = False
tac, sa, sp, LG = env(UF)
r, g = veto(sp, sa, UF, "A1.2", 604)
check("HV_FLANK_ON off: old behaviour, A1.2 waits as reserve behind A1.3",
      r and g and g[0]["name"].startswith("Reserve"), g)
HV.HV_FLANK_ON = True
UB = [un("A1.2", HEAVY, 0, -10), un("A1.3", MID, 0, 80), un("E1.1", PIKE, 0, 100)]
tac, sa, sp, LH = env(UB)
r, g = veto(sp, sa, UB, "A1.2", 604)
check("heavy right behind the own fighter (no open flank on its side): waits as reserve as before",
      r and g and g[0]["name"].startswith("Reserve"), g)
UT = [un("A1.2", HEAVY, 200, 100), un("A1.3", MID, 0, 80), un("E1.1", PIKE, 0, 100)]
tac, sa, sp, LT = env(UT)
r, g = veto(sp, sa, UT, "A1.2", 604)
check("bound enemy beyond HV_FLANK_M (200 m): reserve as before", r and g and g[0]["name"].startswith("Reserve"), g)
# full step guard: the street net hands HV1 the real length (every veto length = way cost minus its penalties)
ways, vl, rw0, real_veto = [], [], STR.round_way, HV.veto


def rw(*a, **k):
    w = rw0(*a, **k)
    if w is not None and k.get("extra"):
        ways.append((w["L2"], w["L2"] - sum(k["extra"].get(e["id"], 0.0) for e in w["es"])))
    return w


def vt(sp_, sa_, st_, u_, length, *a, **k):
    vl.append(length)
    return real_veto(sp_, sa_, st_, u_, length, *a, **k)


STR.round_way, HV.veto = rw, vt
second.append(un("E1.7", PIKE, 111, 174))   # an enemy on the way round: its streets cost SN_FOE_COST_M more
mx0, STR.SN_MAX_EXTRA_M = STR.SN_MAX_EXTRA_M, 99999.0   # the penalised way is still taken (reaches the HV1 hook)
try:
    street([HEAVY] * len(XY), True)
finally:
    STR.round_way, HV.veto = rw0, real_veto
    second.pop()
    STR.SN_MAX_EXTRA_M = mx0
pen = [(c, r) for c, r in ways if c > r + 1.0]
check("full step: the street net hands HV1 the real length, never a cost with the foe-street penalty (%d vetoes, %d of "
      "%d ways penalised)" % (len(vl), len(pen), len(ways)),
      vl and pen and not any(abs(v - c) < 1e-6 for v in vl for c, _r in pen)
      and any(abs(v - r) < 1e-6 for v in vl for _c, r in pen), (vl[:4], pen[:4]))

print("RESULT hv1: %s (%d errors)" % ("OK" if not fails else "FAILS", len(fails)))
sys.exit(len(fails))
