"""test_twai_aln1c.py - ALN1c: ALN1 measures a unit of a VIL1 or FORT1 gap attack group against its own gap group
(the front of the other units of that gap, on the axis toward its target; team = every unit of the gap), not the line
1 median (game test 20261207_011840 battle B: the Epirus foot in the village streets was clamped against line 1 far
behind and "just stood in the streets"). A unit far ahead of its own gap group at a bad value is still clamped.
Synthetic positions in metres (the line faces +z). Start: python twai_dev\\tests\\test_twai_aln1c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_scene as S   # sets TWAI_GAME to a fresh temp folder before any runtime import
import twai_alone as AL  # noqa: E402
AL.ALN1_VIL_HOLD_ON = False   # round 2 H2(a) pinned off: section D measures a 'VIL1 hold' group against line 1
import twai_exec as X  # noqa: E402
import twai_general2 as G2  # noqa: E402
import twai_genfind as GF  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

V.VIL4G_ALN_ON = False   # VIL4g measures a gap unit's own lead (other log text); this test pins the ALN1c scene (test_twai_vil4g)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
PIKE, SWORD = "Gre_Bronze_Shield_Pike", "Gal_Shortswordsmen"
fails = []
N = [0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": 30.0, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(units):
    return {"tick": 400, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}, "phase": "battle"}


def tactician(st):
    logs = []
    t = T.Tactician(DB, log=logs.append)
    t.battle = {"kind": "siege", "ai": "attacker", "battle_type": "settlement_unfortified"}
    t.phase, t.phase_since, t.plan = "hold", 0, {"intent": "x", "posture": "attack"}
    t.roles = {u["id"]: "line1" for u in st["units"] if u["side"] == "A"}
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t, logs


def executor(names):
    ex = X.Executor()
    for uid, name in names.items():
        ex.mem[uid] = {"group": {"name": name, "task": "move"}, "home": None}
    return ex


LINE = [unit("A1.2", PIKE, -60, 0), unit("A1.3", PIKE, -30, 0), unit("A1.4", PIKE, 0, 0), unit("A1.6", PIKE, 30, 0)]


def run(gap_units, his, names, orders, on=True, line=LINE):
    st = scene(line + gap_units + his)
    t, logs = tactician(st)
    old = AL.ALN1C_ON
    AL.ALN1C_ON = on
    try:
        return AL.apply(t, executor(names), st, dict(orders)), logs, t, st
    finally:
        AL.ALN1C_ON = old


def gap_names(gap="East gap", kind="attack", w="VIL1", ids=("A1.7", "A1.8", "A1.9")):
    return {u: "%s %s %s %s" % (w, gap, u, kind) for u in ids}


# ---------------------------------------------------------------- A. a gap group that moves together: unchanged
GA = [unit("A1.7", PIKE, -20, 290), unit("A1.8", PIKE, 0, 280), unit("A1.9", PIKE, 20, 295)]
HA = [unit("E1.1", SWORD, 0, 410, men=120), unit("E1.2", SWORD, 30, 420, men=120)]
OA = {"A1.7": ("attack", "E1.1", "melee"), "A1.8": ("move", -70.0, 300.0, "run", 0.0),
      "A1.9": ("move", 80.0, 310.0, "run", 0.0)}
print("--- A. three units of 'VIL1 East gap' within 40 m, 290 m ahead of line 1, A1.7 attacks E1.1 120 m ahead")
t0, _l0 = tactician(scene(LINE + GA + HA))
va_gap, va_one = AL.value(t0, GA, HA), AL.value(t0, GA[:1], HA)
check("A0: scene: value of the gap group %.2f over %.1f, of A1.7 alone %.2f under it" % (va_gap, AL.ALN1_VALUE, va_one),
      va_gap >= AL.ALN1_VALUE > va_one, (va_gap, va_one))
o, lg, _t, _s = run(GA, HA, gap_names(), OA)
check("A1: switch on: the attack of A1.7 is unchanged (its gap group is close, the group value is good)",
      o["A1.7"] == OA["A1.7"], o["A1.7"])
check("A2: the mates' orders are unchanged too", o["A1.8"] == OA["A1.8"] and o["A1.9"] == OA["A1.9"], o)
o0, lg0, _t, _s = run(GA, HA, gap_names(), OA, on=False)
check("A3 control: switch off: A1.7 is clamped against line 1 (z about 40, the game test bug)",
      o0["A1.7"][0] == "move" and abs(o0["A1.7"][2] - 40.0) <= 2.5, o0["A1.7"])
oF, _l, _t, _s = run(GA, HA, gap_names(w="FORT1"), OA)
check("A4: a FORT1 gap group is measured the same way (unchanged)", oF["A1.7"] == OA["A1.7"], oF["A1.7"])
GR = [GA[0]] + [dict(x, routing=True) for x in GA[1:]]
oR, _l, _t, _s = run(GR, HA, gap_names(), OA)
check("A5: routing mates with a stale gap group name do not count: A1.7 is alone, line 1 reference (z about 40)",
      oR["A1.7"][0] == "move" and abs(oR["A1.7"][2] - 40.0) <= 2.5, oR["A1.7"])

# ---------------------------------------------------------------- B. one unit far ahead of its gap group: clamped
print("--- B. A1.7 runs 120 m ahead of its two mates into strong foot (value under 1)")
GB = [unit("A1.7", PIKE, 0, 400), unit("A1.8", PIKE, -20, 280), unit("A1.9", PIKE, 20, 280)]
HB = [unit("E1.1", SWORD, 0, 470, men=260), unit("E1.2", SWORD, 30, 480, men=260)]
OB = {"A1.7": ("attack", "E1.1", "melee"), "A1.8": ("move", -20.0, 300.0, "walk", 0.0),
      "A1.9": ("move", 20.0, 300.0, "walk", 0.0)}
t0, _l0 = tactician(scene(LINE + GB + HB))
vb = AL.value(t0, GB, HB)
check("B0: scene: value of the whole gap group %.2f under 1" % vb, vb < 1.0, vb)
o, lg, _t, _s = run(GB, HB, gap_names(), OB)
check("B1: A1.7 stops %d m ahead of its gap group's front (z about 320), walk" % AL.ALN1_AHEAD_M,
      o["A1.7"][0] == "move" and abs(o["A1.7"][2] - 320.0) <= 2.5 and o["A1.7"][3] == "walk", o["A1.7"])
check("B2: logged 'ALN1c: A1.7 target ... ahead of its gap group'",
      any(x.startswith("ALN1c: A1.7 target") and "ahead of its gap group" in x for x in lg),
      [x for x in lg if x.startswith("ALN1")])

# ---------------------------------------------------------------- C. a flank gap: measured along its own way in
print("--- C. the West gap: the gap group goes west (across the battle axis), A1.7 runs 120 m ahead of it")
GC = [unit("A1.7", PIKE, -400, 10), unit("A1.8", PIKE, -280, 0), unit("A1.9", PIKE, -280, 20)]
HC = [unit("E1.1", SWORD, -470, 10, men=260), unit("E1.2", SWORD, -480, 40, men=260)]
OC = {"A1.7": ("attack", "E1.1", "melee"), "A1.8": ("move", -300.0, 0.0, "walk", 270.0),
      "A1.9": ("move", -300.0, 20.0, "walk", 270.0)}
o, lg, _t, _s = run(GC, HC, gap_names(gap="West gap 2"), OC)
check("C1: switch on: A1.7 stops 40 m west of its gap group's front (x about -320)",
      o["A1.7"][0] == "move" and abs(o["A1.7"][1] + 320.0) <= 3.0 and abs(o["A1.7"][2] - 10.0) <= 3.0, o["A1.7"])
o0, _l, _t, _s = run(GC, HC, gap_names(gap="West gap 2"), OC, on=False)
check("C2 control: switch off: the battle axis sees no lead, A1.7 runs on alone", o0["A1.7"] == OC["A1.7"], o0["A1.7"])

# ---------------------------------------------------------------- D. the old reference stays where it should
print("--- D. other groups: line 1 reference as before")
for nm, names in (("Free flank", {u: "Free flank %s" % u for u in ("A1.7", "A1.8", "A1.9")}),
                  ("VIL1 hold", {u: "VIL1 hold East gap %s" % u for u in ("A1.7", "A1.8", "A1.9")}),
                  ("gap group of one", dict(gap_names(ids=("A1.7",)), **{"A1.8": "VIL1 South gap A1.8 attack",
                                                                         "A1.9": "VIL1 North gap A1.9 attack"}))):
    on_, _l, _t, _s = run(GA, HA, names, OA)
    off_, _l, _t, _s = run(GA, HA, names, OA, on=False)
    check("D: a '%s' group: clamped against line 1 as before (z about 40), same as switch off" % nm,
          on_["A1.7"] == off_["A1.7"] and on_["A1.7"][0] == "move" and abs(on_["A1.7"][2] - 40.0) <= 2.5,
          (on_["A1.7"], off_["A1.7"]))

# ---------------------------------------------------------------- E. names
print("--- E. gap keys from the executor's group names")
names = {"A1.7": "VIL1 North gap 2 A1.7 to the centre", "A1.8": "VIL1 North gap 2 A1.8 stage",
         "A1.9": "FORT1 North gap 2 A1.9 through", "A1.10": "VIL1 missiles A1.10", "A1.11": "VIL1 riders A1.11 lurk",
         "A1.12": "VIL1 general A1.12", "A1.13": "VIL1 hold North gap 2 A1.13", "A1.14": "VIL1 North gap 2 A1.7 stage"}
own = [{"id": u} for u in names]
k = AL.gap_keys(executor(names), own)
check("E1: VIL1 and FORT1 gap attack groups keyed by writer and gap (a number suffix kept), others not",
      k == {"A1.7": ("VIL1", "North gap 2"), "A1.8": ("VIL1", "North gap 2"), "A1.9": ("FORT1", "North gap 2")}, k)

# real VIL1 names: a village attack (fake village model as in test_twai_vil4a) builds them
import twai_village as V  # noqa: E402


def village_names():
    m = V.VillageModel.__new__(V.VillageModel)
    m.tile, m.size, m.houses, m.plaza, m.plaza_r = "settlement_test/test_minor_city_a", "minor_a", [], (0.0, 0.0), 20
    m.nodes, m.streets, m.links, m.entries = {}, [], [], []
    for i, (x, z) in enumerate([(0, 150), (150, 0), (0, -150), (-150, 0)]):
        m.nodes[100 + i] = {"id": 100 + i, "kind": "entry", "c": (x, z), "poly": []}
        m.nodes[200 + i] = {"id": 200 + i, "kind": "area", "c": (x * 0.6, z * 0.6), "poly": []}
        m.entries.append(100 + i)
        m.streets.append({"a": 100 + i, "b": 200 + i, "width": 20, "len": 60.0})
    sq = lambda r: [(-r, -r), (r, -r), (r, r), (-r, r)]   # noqa: E731
    m.zones = {0: [sq(950), sq(220)], 1: [sq(220)]}
    m.finish()
    foot = ["A1.%d" % i for i in range(2, 8)]
    us = [unit("A1.1", "Rom_General", 0, -560)] + [unit(u, PIKE, -75 + 30 * k, -420) for k, u in enumerate(foot)]
    us += [unit("E1.%d" % i, SWORD, -45 + 10 * i, 60 + 10 * (i % 3), men=200) for i in range(1, 9)]
    st = dict(scene(us), tick=10)
    t, _lg = tactician(st)
    t.phase, t.anchor = "form", (0.0, -420.0)
    t.roles["A1.1"] = "general"
    t.gabil.avail, t.gabil.known = {}, True
    V.state(t)["model"] = m
    t.step(st)
    ex = X.Executor()   # the real executor: the names _gname reads from its memory
    ex.set_plan({"groups": t.last_groups}, st)
    ex.step(st)
    vn = {g["units"][0]: g["name"] for g in t.last_groups if g["name"].startswith("VIL1 ")}
    return foot, vn, AL.gap_keys(ex, [x for x in st["units"] if x["side"] == "A"])


vfoot, vn, kv = village_names()
check("E2: the real VIL1 attack names (twai_village through the real executor) parse: all six foot in one gap "
      "group, the general not", set(kv) == set(vfoot) and len(set(kv.values())) == 1, (kv, vn))

# ---------------------------------------------------------------- F. full step: real Commander, switch on and off
print("--- F. full step: real Commander over a SceneSim (field battle, no gap group): the switch changes nothing")


def run_sim(on):
    for f in os.listdir(S.GAME_DIR):
        p = os.path.join(S.GAME_DIR, f)
        if f != "twai_trace_off.txt" and os.path.isfile(p):
            os.remove(p)
    S._write_prebattle("AI defender")
    u = S.unit
    A = [u("A1.1", "Rom_General", 0, -400), u("A1.2", PIKE, -60, -200), u("A1.3", PIKE, 0, -200),
         u("A1.4", PIKE, 60, -200)]
    E = [u("E1.1", "Car_General", 0, 320), u("E1.2", SWORD, 0, 60), u("E1.3", SWORD, 60, 60)]
    sim = S.SceneSim(A + E, {e.id: S.hold(40) for e in E})
    logs, out = [], []
    old = AL.ALN1C_ON
    AL.ALN1C_ON = on
    try:
        GF.new_battle(S.DB, logs.append, None)
        cmd = G2.Commander(G2.NoBackend(), S.DB, S.GAME_DIR, logs.append, G2.NullDiag())
        cmd.level = "easy"
        seq = 1000
        for _i in range(12):
            sim.step()
            st = X.parse_state(sim.state_text())
            lines = cmd.tick(st) or []
            out.append(sorted(lines))
            if lines:
                seq += 1
                sim.apply("seq=%d\n%s\nend\n" % (seq, "\n".join(lines)))
    finally:
        AL.ALN1C_ON = old
    return out, logs


f_on, l_on = run_sim(True)
f_off, l_off = run_sim(False)
check("F1: no 'ALN1 error' with the switch on or off", not any("ALN1 error" in x for x in l_on + l_off),
      [x for x in l_on + l_off if "ALN1 error" in x])
check("F2: field battle: the same order lines with the switch on and off", f_on == f_off)
check("F3: switch default on", __import__("importlib").reload(AL).ALN1C_ON is True)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
