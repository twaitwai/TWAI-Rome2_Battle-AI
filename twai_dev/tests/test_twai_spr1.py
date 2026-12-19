"""test_twai_spr1.py - SPR1 (owner report 19.12.): a spear blocker in a settlement defence holds its post instead of
charging an enemy that comes at it (twai_spearblock.py; hooks in twai_tactics siege_step/choke_group/fallback_override,
twai_citywall2, twai_cityshrink, twai_village, twai_vilsquare).
A. module checks on a synthetic unit db (no game data, runs in both repos): spear test, settlement test, the hold, what
   it lets through (melee, rescue, enemy at the post, routing, withdrawn, field, switch off), fix() and engage().
B. full siege steps on the real city greek_port_a (Rome II data; SKIP without twai_units.json or twai_karten).
C. full village steps: a VIL1 gap holder and a VIL4e entry holder (Rome II roman_minor_port_b with the DeI units, or
   Attila nordic_city_b with the vanilla units; SKIP without).
Start: python twai_dev\\tests\\test_twai_spr1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_ON = False   # STR1 07.12.: the SB1 scenes measure the old cost forecast ratios
import math
import os
import sys

import twai_paths as P
import twai_spearblock as SPR
import twai_tactics as T

fails, N, SKIPS = [], [0], []


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def skip(part, why):
    SKIPS.append(part)
    print("SKIP  %s (%s)" % (part, why))


def bear(p, q):
    return math.degrees(math.atan2(q[0] - p[0], q[1] - p[1])) % 360.0


def un(uid, typ, x, z, men=150, kind="inf", face=None, routing=False):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": routing, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "spear": False,
            "bearing": bear((x, z), face) if face else 0.0, "general": uid.endswith(".1")}


def mkst(units, tick, phase="battle"):
    st = {"tick": tick, "phase": phase, "units": [dict(u) for u in units], "buildings": {}, "vehicles": {}}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


def spr1(log):
    return [x for x in log if x.startswith("SPR1: ")]


# ---------------------------------------------------------------- A. module checks (synthetic db)
SYN = T.UnitDB(data={"S_SPEAR": {"role": "spear_inf", "men": 150}, "S_HOPL": {"role": "pike_inf", "men": 150},
                     "S_SWORD": {"role": "melee_inf", "men": 150}, "S_SWSP": {"role": "melee_inf", "spear": True},
                     "S_CAV": {"role": "melee_cav", "spear": True}, "S_BOW": {"role": "missile_inf"},
                     "S_GEN": {"role": "general"}})


class Walled:
    """A walled city stub: siege_def() needs walled and inside; every point is inside."""
    walled, inside, plaza, gates = True, [(0, 0)], (0.0, 0.0), []

    def is_inside(self, x, z):
        return True


def tac_syn(kind="siege", ai="defender", city=True, bt=None):
    log = []
    td = T.Tactician(SYN, log=log.append)
    td.battle = {"kind": kind, "ai": ai, "text": "BATTLE TYPE " + kind.upper()}
    if bt:
        td.battle["battle_type"] = bt
    td.city = Walled() if city else None
    return td, log


SPOT = (0.0, 0.0)


def scene_a(holder="S_SPEAR", ex=0.0, ez=35.0, hx=0.0, hz=0.0, other=None, routing=False):
    us = [un("A1.1", "S_GEN", 0, -200), un("A1.2", holder, hx, hz, face=(ex, ez), routing=routing),
          un("E1.5", "S_SWORD", ex, ez, face=(hx, hz))]
    if other:
        us.append(un("A1.3", "S_SWORD", other[0], other[1]))
    return us


print("--- A. module checks")
td, log = tac_syn()
check("A1 switch on by default, radius 12 m", SPR.SPR1_ON is True and SPR.SPR1_HOLD_M == 12.0, (SPR.SPR1_ON, SPR.SPR1_HOLD_M))
words = {t: SPR.spear(td, un("A1.2", t, 0, 0, kind="cav" if t == "S_CAV" else "inf"))
         for t in ("S_SPEAR", "S_HOPL", "S_SWORD", "S_SWSP", "S_CAV", "S_BOW")}
check("A2 spear test: spears, hoplites (pike_inf), a melee_inf with the spear flag; not swords, riders, archers",
      words == {"S_SPEAR": "spears", "S_HOPL": "hoplites", "S_SWORD": None, "S_SWSP": "spears", "S_CAV": None,
                "S_BOW": None}, words)
check("A3 the general is no spear holder", SPR.spear(td, un("A1.1", "S_SPEAR", 0, 0)) is None)
tf, _l = tac_syn(kind="field", city=False)
tv, _l = tac_syn(kind="siege", city=False, bt="settlement_unfortified")
tva, _l = tac_syn(kind="siege", ai="attacker", city=False, bt="settlement_unfortified")
check("A4 settlement: walled defence and village defence yes; field, village attack and deployment no",
      SPR.settlement(td, {}) and SPR.settlement(tv, {}) and not SPR.settlement(tf, {})
      and not SPR.settlement(tva, {}) and not SPR.settlement(td, {"phase": "deploy"}),
      (SPR.settlement(td, {}), SPR.settlement(tv, {}), SPR.settlement(tf, {}), SPR.settlement(tva, {})))

st = mkst(scene_a(), 100)
h = SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT, "gate block")
check("A5 spear blocker at its point, enemy foot 35 m off: halt where it stands, facing the enemy",
      h == {"task": "halt", "face": [0.0, 35.0]}, h)
check("A6 one log line: 'SPR1: A1.2 (spears, gate block) holds its post at (0, 0) facing E1.5 (35 m) ...'",
      spr1(log) == ["SPR1: A1.2 (spears, gate block) holds its post at (0, 0) facing E1.5 (35 m) instead of charging"],
      spr1(log))
SPR.hold(td, mkst(scene_a(), 101), mkst(scene_a(), 101)["by_id"]["A1.2"], mkst(scene_a(), 101)["by_id"]["E1.5"], SPOT)
check("A7 the same episode logs no second line", len(spr1(log)) == 1, spr1(log))
st = mkst(scene_a(), 101 + SPR.SPR1_CLEAR_S + 1)
SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
check("A8 a new episode after SPR1_CLEAR_S logs again", len(spr1(log)) == 2, spr1(log))
st = mkst(scene_a(hz=-30.0, ez=20.0), 200)
h = SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
check("A9 holder 30 m off its point: move back to the point facing the enemy (walk under 40 m)",
      h and h["task"] == "move" and h["to"] == [0.0, 0.0] and h["face"] == [0.0, 20.0] and h["run"] is False
      and h["positions"] == [{"unit": "A1.2", "x": 0.0, "z": 0.0}], h)
st = mkst(scene_a(hz=-30.0, ex=20.0, ez=-15.0), 205)
h = SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
check("A9b holder 30 m off its point, the enemy 25 m from it: halt where it stands (no walk in VIL4e's M1 band)",
      h == {"task": "halt", "face": [20.0, -15.0]}, h)
st = mkst(scene_a(ez=6.0), 210)
check("A10 in melee (enemy 6 m, NR1 melee evidence): the attack goes through, it fights where it stands",
      SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT) is None)
st = mkst(scene_a(ez=20.0), 211)
h = SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
check("A11 enemy 20 m off without melee evidence yet: still the halt (wait until the melee runs)",
      h is not None and h["task"] == "halt", h)
st = mkst(scene_a(ez=45.0, other=(0.0, 60.0)), 220)
check("A12 rescue (the enemy fights another own unit): SB1's rule decides, SPR1 lets the attack through",
      SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT) is None)
st = mkst(scene_a(hz=-30.0, ez=5.0), 230)
check("A13 the enemy stands on the post (within 12 m of the point): the attack goes through",
      SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT) is None)
st = mkst(scene_a(holder="S_SWORD"), 240)
check("A14 a sword blocker keeps its counter-charge", SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
      is None)
st = mkst(scene_a(routing=True), 250)
check("A15 routing wins: a routing spear gets no hold", SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
      is None)
td.withdrawn = {"A1.2"}
st = mkst(scene_a(), 251)
check("A16 safety wins: a withdrawn spear gets no hold", SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT)
      is None)
td.withdrawn = set()
st = mkst(scene_a(), 252)
check("A17 field battle unchanged", SPR.hold(tf, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT) is None)
check("A18 village defence: the same halt", SPR.hold(tv, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT, "gap")
      == {"task": "halt", "face": [0.0, 35.0]})
SPR.SPR1_ON = False
try:
    check("A19 switch off: old behaviour (no hold, fix and engage unchanged)",
          SPR.hold(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.5"], SPOT) is None
          and SPR.engage(td, st, st["by_id"]["A1.2"], 25) == 25)
finally:
    SPR.SPR1_ON = True
td.siege_roles = {"A1.2": ("block", "West gate"), "A1.3": ("reserve", None)}
g = {"name": "Block A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.5", "run": True, "on_target_lost": "halt"}
f = SPR.fix(td, st, st["by_id"]["A1.2"], g, SPOT)
check("A20 fix(): the gate block's attack becomes its halt under the same name, no target",
      f == {"name": "Block A1.2", "units": ["A1.2"], "task": "halt", "face": [0.0, 35.0]}, f)
td.siege_roles["A1.2"] = ("reserve", None)
check("A21 fix(): a reserve keeps its attack (no blocker post)", SPR.fix(td, st, st["by_id"]["A1.2"], g, SPOT) is g)
mv = {"name": "Block A1.2", "units": ["A1.2"], "task": "move", "to": [0, 0]}
check("A22 fix(): a move stays as it is; a bad group or unit never raises",
      SPR.fix(td, st, st["by_id"]["A1.2"], mv, SPOT) is mv and SPR.fix(td, st, None, g, SPOT) is g
      and SPR.fix(object(), {}, {"id": "x"}, g, None, "gap") is g and SPR.hold(object(), {}, {"id": "x"}, {}, None) is None)
check("A23 engage(): a spear on the fall back line reacts within 12 m, a sword keeps 25 m, field 25 m",
      SPR.engage(td, st, st["by_id"]["A1.2"], 25) == 12.0
      and SPR.engage(td, st, un("A1.4", "S_SWORD", 0, 0), 25) == 25
      and SPR.engage(tf, st, st["by_id"]["A1.2"], 25) == 25)

# ---------------------------------------------------------------- B. full siege steps (real city, Rome II data)
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
UNITS = P.data_path(GAME, "twai_units.json")
HOP, LEG, HAS = "GAR_Gre_Garrisoned_Hoplites", "Rom_Armour_Legionaries", "Rom_Hastati"
print("--- B. full siege steps (greek_port_a)")
city = None
if os.path.exists(UNITS) and os.path.isdir(KARTEN):
    try:
        import twai_stadt as S
        city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    except Exception as ex:  # noqa: BLE001
        city = None
        skip("B", "no city greek_port_a: %s" % ex)
else:
    skip("B", "no twai_units.json or no twai_karten")
if city is not None:
    DB = T.UnitDB(UNITS)
    CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
    WEST = (-86.5, 90.1)   # the block spot of the West gate (Tactician.block_spot)

    def siege(units, roles, tick=600):
        lg = []
        tdx = T.Tactician(DB, log=lg.append)
        tdx.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
        tdx.city, tdx.city_ok, tdx.place_fn = city, True, city.place_of
        s0 = mkst(units, 50)
        s0["caps"] = set(CAPS)
        tdx.step(s0, {})
        tdx.siege_roles.update(roles)
        del lg[:]
        s1 = mkst(units, tick)
        s1["caps"] = set(CAPS)
        tdx.step(s1, {})
        return tdx, lg

    def gate(typ, e=(-60.0, 75.0)):
        us = [un("A1.1", HOP, 137, 33), un("A1.3", typ, WEST[0], WEST[1], face=e), un("E1.7", HAS, e[0], e[1], face=WEST)]
        tdx, lg = siege(us, {"A1.3": ("block", "West gate")})
        return next((g for g in (tdx.last_groups or []) if "A1.3" in g["units"]), None), lg

    g, lg = gate(HOP)
    check("B1 full step: hoplite gate block, E1.7 inside 30 m off: 'Block A1.3' halts facing E1.7, no attack",
          g is not None and g["name"] == "Block A1.3" and g["task"] == "halt" and g.get("face") == [-60.0, 75.0]
          and any(x.startswith("SPR1: A1.3 (hoplites, gate block)") for x in lg), (g, spr1(lg)))
    g, lg = gate(LEG)
    check("B2 full step: a sword gate block still attacks E1.7", g is not None and g["task"] == "attack"
          and g.get("target") == "E1.7" and not spr1(lg), (g, spr1(lg)))
    SPR.SPR1_ON = False
    try:
        g, lg = gate(HOP)
        check("B3 full step, switch off: the hoplite gate block attacks E1.7 as before",
              g is not None and g["task"] == "attack" and not spr1(lg), (g, spr1(lg)))
    finally:
        SPR.SPR1_ON = True
    g, lg = gate(HOP, e=(-82.0, 86.0))
    check("B4 full step: in melee (E1.7 6 m off, NR1 melee evidence) the attack goes through", g is not None and g["task"] == "attack",
          g)
    SQ = tuple(city.plaza)

    def square(typ):
        import twai_citywall2 as CW   # the scene keeps the reserves free (precaution gate blocks off, as test_twai_sb1)
        CW.SG1_GATE_ON = False
        try:
            us = [un("A1.1", HOP, 180, 0), un("A1.9", typ, SQ[0], SQ[1], face=(136, 95)),
                  un("E1.4", HAS, 136, 85, face=SQ)]
            tdx, lg = siege(us, {"A1.9": ("square", None)})
        finally:
            CW.SG1_GATE_ON = True
        return next((g for g in (tdx.last_groups or []) if "A1.9" in g["units"]), None), lg

    g, lg = square(HOP)
    check("B5 full step: the hoplite square holder holds the square against E1.4 (48 m, free): no attack",
          g is not None and g["task"] in ("halt", "move") and g["name"] == "Square A1.9"
          and any(x.startswith("SPR1: A1.9 (hoplites, square)") for x in lg), (g, spr1(lg)))
    g, lg = square(LEG)
    check("B6 full step: a sword square holder still attacks E1.4", g is not None and g["task"] == "attack", g)

# ---------------------------------------------------------------- C. full village steps (real village map)
print("--- C. full village steps")
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(os.path.dirname(HERE)), "twai_mod", "data")
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
# (unit json, map tile, size or None for the minor map list, spear type, sword type, general rider)
VILLAGES = [(os.path.join(MOD_CODE, "twai_units.json"), "roman_minor_port_b", None, "Gre_Hoplites", "Rom_Legionaries",
             "Ita_Noble_Cav"),                                                                       # Rome II (DeI)
            (os.path.join(DATA, "twai_units_vanilla.json"), "settlement_nordic_cities/nordic_city_b", "minor",
             "att_ger_germanic_levy", "att_ger_langobard_clubmen", "att_ger_germanic_mounted_warband")]   # Attila
VM = None
if os.path.isdir(KARTEN):
    import twai_village as V
    import twai_vilsquare as VS
    for path, tile, size, vsp, vsw, vgen in VILLAGES:
        if not os.path.exists(path):
            continue
        try:
            if size is None:
                VM = V.load(KARTEN, *[x for x in V.minor_maps(KARTEN) if x[0].endswith(tile)][0])
            else:
                VM = V.load(KARTEN, tile, size)
        except Exception:  # noqa: BLE001
            VM = None
        if VM is not None and getattr(VM, "gaps", None):
            VDB, VSPEAR, VSWORD, VGEN = T.UnitDB(path), vsp, vsw, vgen
            print("      village %s, spear %s, sword %s" % (tile, vsp, vsw))
            break
        VM = None
if VM is None:
    skip("C", "no village map with its unit data on this PC")
if VM is not None:
    PZ = VM.plaza

    def vunit(uid, x, z, typ):
        role = VDB.role_of({"type": typ})
        return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if T.is_cav(role) else "inf", "x": float(x),
                "z": float(z), "bearing": 0.0, "men": 150, "routing": False, "moving": False, "visible": True,
                "ammo": None, "general": uid == "A1.1", "gen_set": True, "width": None, "hidden": False,
                "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False, "alt": None,
                "ability": None}

    def vstate(tick, pos):
        us = [vunit(k, p[0], p[1], ty) for k, (ty, p) in pos.items()]
        return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}

    def vtac(lg, latch):
        t = T.Tactician(VDB, log=lg.append)
        t.anchor, t.face = (PZ[0], PZ[1]), (300.0, -170.0)
        t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
        t.roles = {"A1.1": "general"}
        t.phase, t.phase_since, t.step_since = "engage", 0, 0
        t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
        t.gabil.avail = {}
        t.gabil.known = True
        s = V.state(t)
        s["model"] = VM
        if latch:
            s["vil4e_latch"] = True
        s["mode"], s["ratio"] = "hold", 0.6
        t.verdict.level = "even"
        t.verdict.update = lambda *a, **k: t.verdict.level
        t.fatigue.level = lambda uid, default=None: 0.0
        return t

    def word(typ):
        return SPR.spear(vtac([], False), vunit("A1.2", 0, 0, typ))

    def gap(typ, ticks=3):
        """VIL1 gap holders (many holders, no VIL4e): an enemy stands 27 m out of a held gap, in front of its holder."""
        lg = []
        t = vtac(lg, False)
        pos = {"A1.1": (VGEN, PZ)}
        for i in range(2, 14):
            pos["A1.%d" % i] = (typ, (PZ[0] + i, PZ[1]))
        t.step(vstate(10, dict(pos, **{"E1.50": (VSWORD, (PZ[0] + 600, PZ[1] - 400))})))
        plan = V.state(t)["hplan"]["plan"]
        gp = next(x for x in sorted(VM.gaps, key=lambda x: x["name"]) if plan.get(x["name"]))
        uid = plan[gp["name"]][0]
        for k in list(pos):
            g1 = next((g for g in t.last_groups if k in g["units"]), None)
            if k != "A1.1" and g1 and g1.get("to"):
                pos[k] = (typ, tuple(g1["to"]))
        e = (gp["pt"][0] + gp["out"][0] * 27.0, gp["pt"][1] + gp["out"][1] * 27.0)
        pos["E1.6"] = (VSWORD, e)
        del lg[:]
        for i in range(ticks):
            t.step(vstate(20 + i, pos))
        own_g = {x: next((g for g in t.last_groups if x in g["units"]), None) for x in plan[gp["name"]]}
        mine = [x for x, g in own_g.items() if g and g["name"].startswith("VIL1 hold %s " % gp["name"])] or [uid]
        uid = min(mine, key=lambda x: math.hypot(pos[x][1][0] - e[0], pos[x][1][1] - e[1]))   # VIL8: holders side by side
        return own_g.get(uid) or next((g for g in t.last_groups if uid in g["units"]), None), lg, uid, gp["name"]

    g, lg, uid, gname = gap(VSPEAR)
    check("C1 village: the spear gap holder holds its gap ('VIL1 hold <gap> <uid>', halt facing the enemy 27 m out)",
          g is not None and g["name"] == "VIL1 hold %s %s" % (gname, uid) and g["task"] == "halt"
          and any(x.startswith("SPR1: %s (%s, gap)" % (uid, word(VSPEAR))) for x in lg), (g, spr1(lg)))
    g, lg, uid, gname = gap(VSWORD)
    check("C2 village: a sword gap holder still fights ('... fight' attack)",
          g is not None and g["name"].endswith(" fight") and g["task"] == "attack", g)
    SPR.SPR1_ON = False
    try:
        g, lg, uid, gname = gap(VSPEAR)
        check("C3 village, switch off: the spear gap holder attacks as before", g is not None and g["task"] == "attack",
              g)
    finally:
        SPR.SPR1_ON = True

    ENT = sorted(VS.entries(T.Tactician(VDB), vstate(1, {}), {}, VM), key=lambda x: x["name"])

    def entry(typ):
        """VIL4e entry holders (4 holders); an enemy stands 28 m out of a held slot (VIL5's brace does not fire)."""
        lg = []
        t = vtac(lg, True)
        pos = {"A1.1": (VGEN, PZ)}
        for i, x in enumerate(ENT[:4]):
            pos["A1.%d" % (i + 4)] = (typ, x["slot"])
        t.step(vstate(10, dict(pos, **{"E1.50": (VSWORD, (PZ[0] + 600, PZ[1] - 400))})))
        hold = V.state(t)["vil4e"]["hold"]
        by_e = {x["e"]: x for x in ENT}
        for u, e in hold.items():
            pos[u] = (typ, by_e[e]["slot"])
        nw = sorted(hold)[0]
        x = by_e[hold[nw]]
        pos["E1.6"] = (VSWORD, (x["slot"][0] + x["out"][0] * 28.0, x["slot"][1] + x["out"][1] * 28.0))
        del lg[:]
        for i in range(3):
            t.step(vstate(21 + i, pos))
        return next((g for g in t.last_groups if nw in g["units"]), None), lg, nw

    g, lg, nw = entry(VSPEAR)
    check("C4 village VIL4e: the spear entry holder does not charge a standing enemy 28 m off (VIL5 would let it)",
          g is not None and g["task"] == "halt" and any(x.startswith("SPR1: %s (%s, square entry)" % (nw, word(VSPEAR)))
                                                         for x in lg), (g, spr1(lg)))
    g, lg, nw = entry(VSWORD)
    check("C5 village VIL4e: a sword entry holder still fights", g is not None and g["task"] == "attack", g)

    def rear(typ):
        """SPR1 fix 19.12. (session 20261219_101944, A1.2 at Iol): VIL4e's rear guard (VIL7 cover, right after the latch) is
        a free melee unit by a gap; the enemy stands 60 m out of that gap."""
        lg = []
        t = vtac(lg, True)
        pos = {"A1.1": (VGEN, PZ)}
        for i, x in enumerate(ENT):
            pos["A1.%d" % (i + 4)] = (VSPEAR, x["slot"])   # the entries held (spears first), A1.3 is spare
        gp = sorted(VM.gaps, key=lambda g: g["name"])[0]
        rp = (gp["pt"][0] - gp["out"][0] * 10.0, gp["pt"][1] - gp["out"][1] * 10.0)
        pos["A1.3"] = (typ, rp)
        pos["E1.6"] = (VSWORD, (rp[0] + gp["out"][0] * 60.0, rp[1] + gp["out"][1] * 60.0))
        VS._mem(V.state(t), VM)["cover_t"] = 20
        for i in range(3):
            t.step(vstate(21 + i, pos))
        return next((g for g in t.last_groups if "A1.3" in g["units"]), None), lg, rp

    g, lg, rp = rear(VSPEAR)
    check("C6 village VIL4e: a spear rear guard holds its post facing the enemy ('Rearguard A1.3 on E1.6' halt, SPR1 "
          "'rear guard'), no attack 60 m out (Iol A1.2)",
          g is not None and "Rearguard A1.3 on E1.6" in g["name"] and g["task"] == "halt"
          and any(x.startswith("SPR1: A1.3 (%s, rear guard)" % word(VSPEAR)) for x in lg), (g, spr1(lg)))
    g, lg, rp = rear(VSWORD)
    check("C7 village VIL4e: a sword rear guard still attacks (Z13z9 rule)",
          g is not None and "Rearguard A1.3 on E1.6" in g["name"] and g["task"] == "attack", g)

print("%d checks, %d failed%s%s" % (N[0], len(fails), (": " + ", ".join(fails)) if fails else "",
                                    ("; skipped parts " + ", ".join(SKIPS)) if SKIPS else ""))
sys.exit(len(fails))
