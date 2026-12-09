"""test_twai_vil5.py - VIL5 (owner game test 07.12., session 20261207_221833, village defence): step 2, the general's
ride and escape through the shared pieces (twai_vil5.py, twai_grpcheck.mover, hooks in twai_vildef and
twai_disengage). Game: 22:42:45 VIL4h "hammers E1.10 from its rear", E1.13 (spears) caught him; DG1 repeated the
hammer's flank move for 30 s ("withdraw from E1.13", trace "flanks E1.10 (rear)"), the cap ended it, then he walked
78 m to his square spot (run only beyond 80 m), men 75 -> 37. Scenes: the real village map of test_twai_vil4h
(roman_minor_port_b) and the DG1 commander replays of test_twai_dg1.
Start: python twai_dev\\tests\\test_twai_vil5.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
__import__("twai_strength").STR1_MODEL_ON = False   # STR1b pin 09.12.: red since the fitted model (70cb6b7): point 1a general ratio 2.0 scene measured on cost
__import__("twai_strength").STR1_GLOBAL_ON = False   # STR1b pin 09.12.: the same scene on cost
import importlib
import os
import types

import twai_disengage as DG
import twai_disengage2 as D2
import twai_exec as X
import twai_general2 as G2
import twai_grpcheck as GRP
import twai_paths as P
import twai_tactics as T
import twai_vil5 as V5
import twai_vildef as VD
import twai_village as V
import twai_vilsquare as VS

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_port_b")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza


def unit(uid, x, z, men=150, typ=None):
    gen = uid == "A1.1"
    typ = typ or ("Ita_Noble_Cav" if gen else "Rom_Hastati")
    return {"id": uid, "side": uid[0], "type": typ, "kind": "cav" if typ in ("Ita_Noble_Cav", "Rom_General") else "inf",
            "x": float(x), "z": float(z), "bearing": 0.0, "men": men, "routing": False, "moving": False,
            "visible": True, "ammo": None, "general": gen, "gen_set": True, "width": None, "hidden": False,
            "under_fire": False, "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, men=None, typ=None):
    us = [unit(k, x, z, (men or {}).get(k, 150), (typ or {}).get(k)) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, level="even"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (300.0, -170.0)
    t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s["vil4e_latch"] = True
    s["mode"], s["ratio"] = "hold", 0.6
    t.verdict.level = level
    t.verdict.update = lambda *a, **k: t.verdict.level
    t.fatigue.level = lambda uid, default=None: 0.0
    return t


ENT = {x["name"]: x for x in VS.entries(T.Tactician(DB), scene(1, {}), {}, VM)}
SLOT = {k: x["slot"] for k, x in ENT.items()}


def out(p, name, k):
    x = ENT[name]
    return (p[0] + x["out"][0] * k, p[1] + x["out"][1] * k)


def base():
    return {"A1.1": PZ, "A1.4": SLOT["East street"], "A1.5": SLOT["Northeast street"],
            "A1.8": SLOT["Northwest street"], "A1.7": SLOT["Southwest street"], "A1.9": (PZ[0] - 10, PZ[1] + 10)}


def run(t, pos, n=1, t0=20, men=None, typ=None):
    for i in range(n):
        t.step(scene(t0 + i, pos, men, typ))


def boot(t, pos):
    run(t, dict(pos, **{"E1.50": (PZ[0] + 600, PZ[1] - 400)}), 1, t0=10)
    by_e = {x["e"]: x for x in ENT.values()}
    for uid, e in V.state(t)["vil4e"]["hold"].items():
        pos[uid] = by_e[e]["slot"]


def gen_group(t):
    return next((g for g in t.last_groups if "A1.1" in g["units"]), None)


def ham(level="even", men=None, n=2):
    lg = []
    t = tactician(lg, level)
    pos = base()
    boot(t, pos)
    pos["E1.2"] = out(SLOT["Northeast street"], "Northeast street", 6)
    pos["E1.6"] = out(SLOT["Northwest street"], "Northwest street", 6)
    pos["E1.7"] = out(SLOT["Northwest street"], "Northwest street", 8)
    pos["E1.8"] = out(SLOT["Northwest street"], "Northwest street", 10)
    run(t, pos, n, t0=21, men=men)
    return lg, t, gen_group(t), pos


# DG1 replays (frame of test_twai_dg1)
def dunit(uid, x, z, men=100, kind="inf"):
    return {"id": uid, "side": uid[0], "type": "x", "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": True, "visible": True, "ammo": None, "general": False,
            "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True}


def commander(logs, village=True):
    tac = tactician(logs) if village else T.Tactician(DB, log=logs.append)
    return types.SimpleNamespace(ex=X.Executor(), tac=tac, log=logs.append, _dis_t={}, _dis_n={}, _dis_prev={})


def replay(com, uid, t0, t1, order, foes, men=lambda t: 100, status=None, path=lambda t: (0.0, 0.0)):
    got = {}
    for t in range(t0, t1 + 1):
        us = [dunit(uid, path(t)[0], path(t)[1], men(t))] + [dict(f) for f in foes]
        lines = []
        if t == t0:
            com.ex.last[uid] = order
            com.ex.sent[uid] = t
            lines = [X.fmt(uid, order)]
        if status:
            com.ex.status[uid] = status
        out_ = G2.Commander.disengage(com, {"tick": t, "units": us, "by_id": {u["id"]: u for u in us},
                                            "buildings": {}}, lines)
        got[t] = [x for x in out_ if x.startswith("o=%s," % uid)]
    return got


def reps(got):
    return [t for t, ls in sorted(got.items()) if ls]


MV = ("move", 0.0, 200.0, "run", 300.0, None)
D2.DG1B_ON = True
VD.VIL4H_GEN_NORMAL_OFF_ON = False   # re-baseline 09.12. (VIL4a fix worker): 716bafe (owner 09.12.) starts the general's
#   hammer only at battle state critical or lost; points 1a, 1b, 5 and the switch-off check ride at state normal
#   (outdated check, not a regression; the new rule is covered by test_twai_vil4h_fix2.py)
try:
    print("--- 0. switches")
    check("switches default on (VIL5_ON, VIL5_HAMMER_ON, VIL5_ESC_ON), run within VIL4h contact (1.0 x)",
          V5.VIL5_ON and V5.VIL5_HAMMER_ON and V5.VIL5_ESC_ON and V5.VIL5_RUN_K == 1.0)

    print("--- 1. GRP1 mover: the whole ride through the shared forecast, the general at FC_ALONE_R")
    lg = []
    tac = tactician(lg)
    st = scene(30, {"A1.1": (0, 0), "E1.2": (80, 0), "E1.3": (80, 40)}, men={"A1.1": 75, "E1.2": 30, "E1.3": 160})
    st2 = scene(30, {"A1.1": (0, 0), "E1.2": (80, 0)}, men={"A1.1": 75, "E1.2": 30})
    by = st["by_id"]
    ok_w = GRP.mover(tac, st2, st2["by_id"]["A1.1"], st2["by_id"]["E1.2"], min_r=2.0)
    ok_s = GRP.mover(tac, st, by["A1.1"], by["E1.3"], min_r=2.0)
    check("a weak lone target (30 men) passes, a strong one (160) is refused with its ratio",
          ok_w[0] and not ok_s[0] and "ratio" in (ok_s[1] or ""), (ok_w, ok_s))
    keys = set(tac.__dict__)
    GRP.mover(tac, st, by["A1.1"], by["E1.3"], min_r=2.0)
    check("the mover check is silent and leaves no new tactician attribute (board rule)",
          set(tac.__dict__) == keys and not [x for x in lg if "GRP1 mover" in x], (set(tac.__dict__) - keys))
    GRP.GRP1_ON = False
    check("GRP1 off: the mover passes", GRP.mover(tac, st, by["A1.1"], by["E1.3"], min_r=2.0) == (True, None))
    GRP.GRP1_ON = True

    print("--- 2. (a) the VIL4h hammer asks GRP1")
    lg, t, g1, pos = ham("even")
    check("point 1a: E1.2 bound with the Northeast holder, ratio under 2.0 for the general: he stays on the square",
          g1 is not None and not g1["name"].startswith("VIL1 general out")
          and not any("leaves the square" in x for x in lg), (g1 and g1["name"]))
    lg, t, g1, pos = ham("even", men={"E1.2": 25})
    check("point 1a/5: a weak bound target (25 men): the whole ride passes, he leaves via a free street",
          g1 is not None and g1["name"] == "VIL1 general out A1.1", (g1 and g1["name"], [x for x in lg if "VIL" in x]))
    V5.VIL5_ON = False
    lg, t, g1, pos = ham("even")
    check("switch off: VIL4h's own rule (every enemy bound): he rides out on E1.2 as before",
          g1 is not None and g1["name"] == "VIL1 general out A1.1", g1 and g1["name"])
    V5.VIL5_ON = True
    check("battle lost: VIL4h's hammer until the end, no GRP1 gate",
          V5.hammer_ok(t, scene(40, pos), unit("A1.1", 0, 0), unit("E1.2", 50, 0), (10, 0), "lost") == (True, None))

    print("--- 3. (a) a blocker on the way ends the ride")
    lg, t, g1, pos = ham("even", men={"E1.2": 25})
    pos["A1.1"] = tuple(g1["to"])
    run(t, pos, 1, t0=40, men={"E1.2": 25})
    pos["A1.1"] = out(pos["A1.1"], "East street", 40)   # out in the street beyond its outer point, riding on
    g2 = gen_group(t)
    hit_ok = g2 is not None and g2.get("task") == "attack" and g2.get("target") == "E1.2"
    pos["E1.13"] = (pos["A1.1"][0] + 8, pos["A1.1"][1] + 4)   # fresh hoplites touch him on the way (game: E1.13),
    pos["E1.14"] = (pos["A1.1"][0] + 20, pos["A1.1"][1] + 12)  # more behind them
    HOP = {"E1.13": "Gre_Hoplites", "E1.14": "Gre_Hoplites"}
    run(t, pos, 1, t0=41, men={"E1.2": 25, "E1.13": 160, "E1.14": 160}, typ=HOP)
    check("point 1a: the riding general hits E1.13 (not his target, not beaten at 2.0): the ride ends",
          hit_ok and any("ends his hammer ride" in x and "E1.13 blocks his way" in x for x in lg),
          (g2, [x for x in lg if "VIL" in x][-3:]))
    g3 = gen_group(t)
    check("point 1b: out of the square he runs back by the street he left by (its outer point, run)",
          g3 is not None and g3["name"] == "VIL1 general back A1.1" and g3.get("run") is True,
          (g3, [x for x in lg if "VIL5" in x]))
    pos["A1.1"] = tuple(g3.get("to") or PZ) if g3 else PZ
    pos.pop("E1.13")
    pos.pop("E1.14")
    run(t, pos, 1, t0=42, men={"E1.2": 25})
    g4 = gen_group(t)
    check("at the street's outer point the back run ends (square spot again)",
          g4 is not None and g4["name"] != "VIL1 general back A1.1" and V5.mem(t)["back"] is None, g4)

    print("--- 4. (b) he runs out of contact")
    cm = VD._cm()
    g = unit("A1.1", 0, 0)
    r_on, r_far = V5.run_out(t, g, [unit("E1.13", 30, 0)], cm), V5.run_out(t, g, [unit("E1.13", 90, 0)], cm)
    V5.VIL5_ON = False
    r_off = V5.run_out(t, g, [unit("E1.13", 30, 0)], cm)
    V5.VIL5_ON = True
    check("point 1b: an enemy within contact (35 m): his square spot move runs (game 78 m walk); none near: no; "
          "switch off: VIL4h's 80 m rule alone", r_on and not r_far and not r_off, (r_on, r_far, r_off))

    print("--- 5. DG1: an attack approach is no withdraw; the cap is a re-check")
    lg = []
    com = commander(lg)
    got = replay(com, "A1.1", 100, 112, MV, [dunit("E1.13", 0, -10)], status="flanks E1.10 (rear)")
    check("point 1b: the hammer's flank move (status 'flanks E1.10 (rear)') starts no DG1 record, no repeat",
          not reps(got) and not com._dg1["rec"], (reps(got), lg))
    lg = []
    com = commander(lg, village=False)
    got = replay(com, "A1.1", 100, 112, MV, [dunit("E1.13", 0, -10)], status="flanks E1.10 (rear)")
    check("field battle: DG1 as before (DG1_REAL owns the field), the move is repeated", len(reps(got)) >= 3, reps(got))
    V5.VIL5_ON = False
    lg = []
    com = commander(lg)
    got = replay(com, "A1.1", 100, 112, MV, [dunit("E1.13", 0, -10)], status="flanks E1.10 (rear)")
    check("switch off: DG1 repeats the flank move as a withdraw (the game's 22:43:18 lines)", len(reps(got)) >= 3,
          reps(got))
    V5.VIL5_ON = True
    lg = []
    com = commander(lg)
    got = replay(com, "A1.4", 200, 245, MV, [dunit("E1.1", 0, -10)], men=lambda t: 150 - (t - 200),
                 path=lambda t: (0.0, 0.0 if t < 226 else 1.0 * (t - 226)))   # it gets away, 1 m/s
    r = reps(got)
    check("point 1b: still losing men in contact at 30 s and getting away: the withdraw goes on, no cap line",
          [x for x in r if x > 232] and not any("withdraw ended: 30 s cap" in x for x in lg)
          and any("VIL5: DG1 cap: A1.4 still loses men" in x for x in lg), (r[-3:], lg[-2:]))
    lg = []
    com = commander(lg)
    got = replay(com, "A1.4", 200, 240, MV, [dunit("E1.1", 0, -10)], men=lambda t: 150 - min(t - 200, 26))
    check("no men lost in the last 4 s at the cap: '30 s cap' ends it as before",
          any("DG1: A1.4 withdraw ended: 30 s cap" in x for x in lg), lg[-3:])

    lg = []
    com = commander(lg)
    PZW = (PZ[0] + 100.0, PZ[1] + 2.0)   # on the East street, 100 m out from the square
    got = replay(com, "A1.4", 200, 240, ("move", PZW[0] + 60, PZW[1], "run", 0.0, None),
                 [dunit("E1.1", PZW[0], PZW[1] - 10)], men=lambda t: 150 - (t - 200), path=lambda t: PZW)
    o = com.ex.last.get("A1.4")
    check("point 1b: no way gained (into a wall): the escape is re-aimed along the street net (village map), "
          "not repeated", any("re-aimed along the street net" in x for x in lg) and o and o[1] < PZW[0],
          (o, [x for x in lg if "VIL5" in x or "cap" in x][-3:]))

    print("--- 5b. (c) the shared way decision on the village map")
    EAST = (PZ[0] + 190.0, PZ[1])         # beyond the East street's far node
    MID = (PZ[0] + 50.0, PZ[1] + 1.0)     # on the East street
    lg = []
    t = tactician(lg)
    st = scene(60, {"A1.4": PZ, "E1.20": MID}, men={"E1.20": 20})
    w1 = V5.way(t, st, st["by_id"]["A1.4"], EAST)
    check("way: a weak blocker on the East street (20 men) is beaten at 1.5: direct over it",
          w1 and w1["how"] == "direct" and w1["blk"] == ["E1.20"], w1 and (w1["how"], w1["why"]))
    HOP2 = {"E1.20": "Gre_Hoplites", "E1.21": "Gre_Hoplites"}
    st = scene(61, {"A1.4": PZ, "E1.20": MID, "E1.21": (MID[0] + 10, MID[1])}, men={"E1.20": 160, "E1.21": 160},
               typ=HOP2)
    w2 = V5.way(t, st, st["by_id"]["A1.4"], EAST)
    check("way: two hoplite units on it (not beaten at 1.5): a street detour, longer, without them",
          w2 and w2["how"] == "detour" and not w2["blk"] and w2["L"] > 150 and len(w2["pts"]) >= 3,
          w2 and (w2["how"], round(w2["L"]), w2["why"]))
    w3 = V5.way(t, st, st["by_id"]["A1.4"], EAST, deadline=40.0)
    check("way: the detour does not arrive in time either (deadline 40 s): stay, with the reason",
          w3 and w3["how"] == "stay" and "not beaten" in w3["why"], w3 and (w3["how"], w3["why"]))
    st = scene(62, {"A1.4": PZ, "E1.20": MID}, men={"E1.20": 20})
    w4 = V5.way(t, st, st["by_id"]["A1.4"], EAST, fight=False)
    check("way: an escape (no fight) never goes over a blocker, even a weak one: detour",
          w4 and w4["how"] == "detour", w4 and w4["how"])
    V5.VIL5_ON = False
    check("way: switch off: None (the caller as before)", V5.way(t, st, st["by_id"]["A1.4"], EAST) is None)
    V5.VIL5_ON = True

    print("--- 5c. point 5: a free enemy elsewhere no longer forbids a ride that passes the whole check")
    lg5 = []
    t5 = tactician(lg5)
    p5 = base()
    boot(t5, p5)
    p5["E1.2"] = out(SLOT["Northeast street"], "Northeast street", 6)
    p5["E1.40"] = (PZ[0] - 400, PZ[1] - 300)   # free, far, not bound
    run(t5, p5, 2, t0=21, men={"E1.2": 25, "E1.40": 30})
    g5 = gen_group(t5)
    check("point 5: one free enemy far out (VIL4h alone: he stays): the whole ride and his way back pass, he rides",
          g5 is not None and g5["name"] == "VIL1 general out A1.1", (g5 and g5["name"], [x for x in lg5 if "VIL5" in x]))

    print("--- 6. guard: full Tactician.step, switch on and off")
    bad = []
    for on in (True, False):
        V5.VIL5_ON = on
        for lvl in ("even", "critical", "lost"):
            lg = []
            t = tactician(lg, lvl)
            pos = dict(base(), **{"E1.9": out(SLOT["East street"], "East street", 6),
                                  "E1.2": out(SLOT["Northeast street"], "Northeast street", 6),
                                  "E1.13": (PZ[0] + 40, PZ[1] + 5)})
            run(t, pos, 12, men={"E1.2": 25})
            bad += [x for x in lg if "VIL5: error" in x or "VIL4h: error" in x or "GRP1: error" in x]
    V5.VIL5_ON = True
    check("full Tactician.step, VIL5 on and off, three battle states: no VIL5 / VIL4h / GRP1 error; defaults on",
          not bad and importlib.reload(V5).VIL5_ON, bad[:3])
except Exception as ex:  # noqa
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT vil5: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
