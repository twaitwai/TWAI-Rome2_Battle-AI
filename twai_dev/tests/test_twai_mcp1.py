"""test_twai_mcp1.py - MCP1: the hammer hunt chases enemy missile riders by the owner's speed/strength matrix
(twai_mcavprey.py, hook in Tactician.hammer_groups). Synthetic situations (positions in metres, types from
twai_units.json; melee ratios pinned per unit id so the rules are tested, not the unit stats)."""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_cavhold as CH
import twai_mcavprey as MCP
import twai_missileduel as MD
import twai_tactics as T

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
MCP.MCP1_ON = True   # this test sets the switch itself (also under a regression run with it off)

JAV = "inv_tarentine_warrior_missile_cav"      # missile_cav, run 7.5 m/s, range 85 m
HA_SLOW = "Ste_Armour_Horse_Archers"          # missile_cav, run 5.6 m/s, range 150 m
HA_FAST = "3c_Gal_Horse_Archers"              # missile_cav, run 8.0 m/s, range 160 m
FASTCAV = "dk_num_numidian_riders"            # shock_cav, run 10.0 m/s
SLOWCAV = "3c_Ala_Noble_Steppe_Cataphracts"   # shock_cav, run 5.6 m/s
SWORD = "3c_Ala_Alani_Swordsmen"              # melee_inf, run 2.0 m/s
ARCH = "Gre_Archers"                          # missile_inf


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, ammo=None):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": (DB.get(typ) or {}).get("men") or 100, "routing": False, "moving": False, "visible": True,
            "ammo": ammo, "general": False, "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


RATIO = {}   # (own id, enemy id) -> melee ratio; default 1.0
_ratio0, _bars0, _fc0 = MCP._ratio, CH.bars, MD.forecast
MCP._ratio = lambda ctx, a, e: RATIO.get((a["id"], e["id"]), RATIO.get(a["id"], 1.0))
CH.bars = lambda tac, kind="rider_rider": (1.3, 1.3, 1.1, 1.1, 20, 10)   # the bar pinned (no KU1 state)
FC = [(1.0, 1.0)]
MD.forecast = lambda tac, u, team, shots: FC[0]


def setup(us, tick=10, rider="A1.5"):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan = "advance", 0, {"intent": "x", "posture": "attack", "min_reserve": 0}
    t.roles = {u["id"]: ("hammer_right" if u["id"] == rider else "line") for u in us if u["side"] == "A"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in us}
    t.notes, t.tick = {}, tick
    return t, logs


def scene(us, tick=10):
    return {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def hunt(t, us, tick=10):
    st = scene(us, tick)
    t.tick = tick
    fwd, lat = t.axes()
    gs = t.hammer_groups(st, t.foes(st), [st["by_id"]["A1.2"]], fwd, lat, set())
    return next((g for g in gs if "A1.5" in g["units"]), {})


def dec(us, rid, eid, tick=10):
    t, logs = setup(us, tick, rid)
    st = scene(us, tick)
    return MCP.decide(t, st, st["by_id"][rid], st["by_id"][eid], t.foes(st), tick)


# wait point of the right hammer: anchor + lat * (20 + 60) - fwd * 30 = (80, -30); A1.2 the own line
def base(rtyp, etyp, r=(80, -30), e=(150, 150), extra=()):
    return [unit("A1.2", SWORD, 0, 0), unit("A1.5", rtyp, *r), unit("E1.1", etyp, *e, ammo=20)] + list(extra)


# --- decide: the matrix
RATIO.clear()
RATIO["A1.5"] = 2.0
d1 = dec(base(FASTCAV, HA_SLOW), "A1.5", "E1.1")
check("1 rule 1: faster and stronger in melee -> chase in melee", d1[:2] == ("melee", 1), d1)
RATIO["A1.5"] = 0.5
d10 = dec(base(FASTCAV, HA_SLOW), "A1.5", "E1.1")
check("2 faster but weak in melee and no missiles -> no chase (rule 3 fall-through)", d10[:2] == (None, 3), d10)
FC[0] = (1.0, 1.0)
d2 = dec(base(HA_FAST, HA_SLOW), "A1.5", "E1.1")
check("3 rule 2: faster, weak in melee, outranges M -> chase with a fire attack", d2[:2] == ("fire", 2), d2)
FC[0] = (2.0, 1.0)
d2b = dec(base(HA_FAST, HA_SLOW), "A1.5", "E1.1")
check("4 rule 2 blocked when MD1's forecast avoids the duel", d2b[:2] == (None, 3), d2b)
FC[0] = (1.0, 1.0)
d4 = dec(base(JAV, HA_FAST), "A1.5", "E1.1")
check("5 rule 4: slower javelin rider, out-ranged by horse archers -> never", d4[:2] == (None, 4), d4)
RATIO["A1.5"] = 3.0
d4g = dec(base(SLOWCAV, HA_FAST), "A1.5", "E1.1")
check("6 rule 4 gate: a slower melee rider is no missile duel -> rule 3 (not pinned: no)", d4g[:2] == (None, 3)
      and "not pinned" in d4g[2], d4g)
# rule 3: M in melee with the own swordsmen A1.3, R slow
us3 = base(SLOWCAV, HA_FAST, r=(150, 60), extra=[unit("A1.3", SWORD, 150, 170)])
d3 = dec(us3, "A1.5", "E1.1")
check("7 rule 3: slower but M pinned in melee, own support there -> melee", d3[:2] == ("melee", 3), d3)
# rule 3b: M beside his swordsmen E1.2 that fight the own swordsmen A1.3
PIN = [unit("E1.2", SWORD, 150, 185), unit("A1.3", SWORD, 150, 205), unit("A1.6", SWORD, 110, 150)]   # A1.6 free
us3b = base(SLOWCAV, HA_FAST, r=(150, 120), extra=PIN)
d3b = dec(us3b, "A1.5", "E1.1")
check("8 rule 3: M beside his foot in melee is pinned; the free own support arrives after R -> no",
      d3b[:2] == (None, 3) and "support late" in d3b[2], d3b)
us3c = base(SLOWCAV, HA_FAST, r=(150, -100), extra=PIN)
d3c = dec(us3c, "A1.5", "E1.1")
check("9 rule 3: same pin, the free own support arrives before R -> melee", d3c[:2] == ("melee", 3), d3c)
# rule 5: his fast rider E1.3 next to M reaches it before R
RATIO["A1.5"] = 2.0
d5 = dec(base(FASTCAV, HA_SLOW, extra=[unit("E1.3", FASTCAV, 160, 160)]), "A1.5", "E1.1")
check("10 rule 5: his support reaches M before R and own support -> no", d5[:2] == (None, 5), d5)

# --- the hunt hook in Tactician.hammer_groups
RATIO.clear()
MCP.MCP1_ON = False
t, logs = setup(base(JAV, HA_FAST))
g = hunt(t, base(JAV, HA_FAST))
check("11 switch off: the old hunt on the horse archers", g.get("name") == "Hunt A1.5" and g.get("target") == "E1.1", g)
MCP.MCP1_ON = True
t, logs = setup(base(JAV, HA_FAST))
g = hunt(t, base(JAV, HA_FAST))
check("12 on: rule 4 rider keeps its wait, logged and excluded", g.get("name") == "Hammer right waits"
      and any(x.startswith("MCP1: A1.5 on E1.1: rule 4") for x in logs)
      and MCP._excluded(MCP._mem(t), "A1.5", "E1.1", 10), (g, logs))
g = hunt(t, base(JAV, HA_FAST), tick=20)
check("13 excluded M is not judged again within MCP_EXCL_S", g.get("name") == "Hammer right waits"
      and sum(1 for x in logs if x.startswith("MCP1:")) == 1, logs)
RATIO["A1.5"] = 2.0
t, logs = setup(base(FASTCAV, HA_SLOW))
g = hunt(t, base(FASTCAV, HA_SLOW))
check("14 on: rule 1 -> Hunt group in melee (no keep_range_m), latched", g.get("name") == "Hunt A1.5"
      and g.get("target") == "E1.1" and "keep_range_m" not in g and MCP._mem(t)["latch"]["A1.5"]["e"] == "E1.1", g)
far = base(FASTCAV, HA_SLOW, r=(150, 100), e=(250, 400))   # M 450 m from the wait, 316 m from R
g = hunt(t, far, tick=11)
check("15 leash on the rider: M beyond 220 m of the wait but within 400 m of R stays hunted",
      g.get("name") == "Hunt A1.5" and g.get("target") == "E1.1", g)
gone = base(FASTCAV, HA_SLOW, r=(150, 100), e=(250, 560))   # 474 m from R
g = hunt(t, gone, tick=12)
check("16 leash broken (over 400 m from R): no hunt, excluded", g.get("name") != "Hunt A1.5"
      and MCP._excluded(MCP._mem(t), "A1.5", "E1.1", 12) and any("leash broken" in x for x in logs), (g, logs))
RATIO.clear()
FC[0] = (1.0, 1.0)
t, logs = setup(base(HA_FAST, HA_SLOW))
g = hunt(t, base(HA_FAST, HA_SLOW))
check("17 rule 2 in the hunt: fire attack with keep_range_m (90 % of 160 m)", g.get("name") == "Hunt A1.5"
      and g.get("keep_range_m") == 144, g)
MD._mem(t)["ban"]["A1.5"] = {"E1.1": 40}
g = hunt(t, base(HA_FAST, HA_SLOW), tick=11)
check("18 MD1 banned M (lost duel): the fire chase ends, M excluded", g.get("name") != "Hunt A1.5"
      and MCP._excluded(MCP._mem(t), "A1.5", "E1.1", 11) and any("MD1 gave up" in x for x in logs), (g, logs))
mix = base(JAV, HA_FAST, extra=[unit("E1.4", ARCH, 60, 170, ammo=20)])
t, logs = setup(mix)
g = hunt(t, mix)
check("19 foot missiles keep the old rule: the rejected horse archers give way to the archers", g.get("name") ==
      "Hunt A1.5" and g.get("target") == "E1.4" and "keep_range_m" not in g, g)
dec0 = MCP.decide
MCP.decide = lambda *a, **k: 1 / 0
t, logs = setup(base(JAV, HA_FAST))
g = hunt(t, base(JAV, HA_FAST))
MCP.decide = dec0
check("20 an MCP1 error gives the old pick (nearest prey), logged once", g.get("target") == "E1.1"
      and sum(1 for x in logs if x.startswith("MCP1 error")) == 1, (g, logs))

MCP._ratio, CH.bars, MD.forecast = _ratio0, _bars0, _fc0
print("%d of 20 checks failed" % len(fails) if fails else "ALL 20 MCP1 CHECKS PASSED")
raise SystemExit(len(fails))
