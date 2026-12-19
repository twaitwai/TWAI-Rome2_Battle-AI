"""test_twai_vil4e.py - VIL4e: a village defence with too few holders for its gaps holds the street entries of the
square (twai_vilsquare, hook in twai_village._defend). Game test 20261207_011840 battle C (the AI defends
roman_minor_city_c with 4 units against 12; 6 gaps, 4 of them open): "It should have stood and, as in the other town,
found and blocked the smallest possible number of street accesses at the square." Real map, types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_vil4e.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_mcover as MC
import twai_paths as P
import twai_tactics as T
import twai_village as V
import twai_vilsquare as VS
import twai_vilthreat as VT
VT.VIL6_ON = False   # VIL6 (17.12.): VIL1 counts all gaps and deals one holder per gap here; the VIL6 deal has test_twai_vil6 and test_twai_vil6b
VS.VIL4E_CITY7_ON = False   # VIL7 pin (owner 17.12. Q1): this test measures the old trigger (holders fewer than gaps or hold check no); the city.7 / SHR1 trigger has test_twai_vil7_square
VS.VIL4E_COVER_ON = False   # VIL7 pin (VILGAP2 cover): the first tick of the square has a rear guard group (the reserve unit nearest to him) before the VIL1 reserve group; the rear guard has test_twai_vil7_square
VS.VIL4E_FREE_ON = False   # round 2 H1 pinned off: this test measures the old reserve point (the capture point itself)

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
KARTEN = P.data_path(P.game_dir(), "twai_karten")
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


MAP = [x for x in V.minor_maps(KARTEN) if x[0].endswith("roman_minor_city_c")][0]
VM = V.load(KARTEN, *MAP)
PZ = VM.plaza
# battle C: A1.1 swords, A1.2 spears, A1.3 a third holder (spears), A1.4 missiles, no general; 12 attackers
OWN_T = {"A1.1": ("Ibe_Scutarii", "inf"), "A1.2": ("Rom_Hastati", "inf"), "A1.3": ("Rom_Hastati", "inf"),
         "A1.4": ("3c_Aux_Archers", "ranged")}
OWN = {"A1.1": (PZ[0] - 20, PZ[1]), "A1.2": (PZ[0], PZ[1]), "A1.3": (PZ[0] + 20, PZ[1]), "A1.4": (PZ[0], PZ[1] - 20)}
HIS = {"E1.%d" % i: (-250 + 40 * i, -470) for i in range(1, 13)}      # south of the village, outside


def unit(uid, x, z, typ, kind, men):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 100 if kind == "ranged" else None,
            "general": uid == "E1.1", "gen_set": True, "width": None, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": False}


def scene(tick, own=None, his=None, men=None):
    own, his = own if own is not None else OWN, his if his is not None else HIS
    us = [unit(k, x, z, OWN_T[k][0], OWN_T[k][1], (men or {}).get(k, 160)) for k, (x, z) in own.items()]
    us += [unit(k, x, z, "Rom_Hastati" if k != "E1.1" else "Rom_General", "inf" if k != "E1.1" else "cav", 160)
           for k, (x, z) in his.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, kind="siege", own_t=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (-50.0, -470.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.roles = {"A1.1": "line1", "A1.2": "line1", "A1.3": "line2", "A1.4": "missile"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": "defender", "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if kind:
        V.state(t)["model"] = VM
    return t


def vgroups(t):
    return {g["units"][0]: g for g in t.last_groups if g["name"].startswith("VIL1 ")}


try:
    VS.VIL4E_ON = True
    # ---------------------------------------------------------------- 1. the entry finder on the real map
    ents = VS.entries(T.Tactician(DB), scene(10), {}, VM)
    check("roman_minor_city_c: 2 street entries of the square for 6 gaps (SHR1 mouths, SB2 ways)",
          len(ents) == 2 and len(VM.gaps) == 6, [(x["name"], x["gaps"]) for x in ents])
    check("every gap's way to the square ends through one of the entries (a gap may use both)",
          {g for x in ents for g in x["gaps"]} == {g["name"] for g in VM.gaps}, [x["gaps"] for x in ents])
    check("each entry slot lies within 60 m of the capture point (SB2_SQUARE_M), not on SHR1's narrow point (80 m)",
          all(V._d(x["slot"], PZ) <= 60.0 for x in ents), [round(V._d(x["slot"], PZ)) for x in ents])
    check("each holder faces out along its street (the face point lies farther from the centre)",
          all(V._d(x["face"], PZ) > V._d(x["slot"], PZ) + 20 for x in ents))

    # ---------------------------------------------------------------- 2. battle C numbers: 3 holders, 6 gaps
    lg = []
    t = tactician(lg)
    st = scene(12)
    t.step(st)
    g = vgroups(t)
    hs = [x for x in g.values() if x["name"].startswith("VIL1 hold square ")]
    check("3 holders for 6 gaps: VIL4e holds the square entries, logged with the trigger (no withdraw)",
          any(x.startswith("VIL4e: too few holders for the gaps (2 live gap holders, VIL1's spare not counted, 6 gaps")
              and "no withdraw" in x for x in lg),
          [x for x in lg if "VIL" in x])
    check("holders on at most 3 square entries, every slot within 60 m of the capture point",
          1 <= len(hs) <= 3 and len({" ".join(x["name"].split()[3:-1]) for x in hs}) == len(hs)
          and all(V._d(x["to"], PZ) <= 60.0 for x in hs), [(x["name"], x.get("to")) for x in hs])
    check("no gap holders (no 'VIL1 hold <gap>' group, no 'gap holders' plan line)",
          not any(" gap" in x["name"] for x in g.values()) and not any(x.startswith("VIL1: gap holders") for x in lg),
          [x["name"] for x in g.values()])
    check("one holder per entry: the two spears hold, the swords (A1.1, holder rank 3) wait at the capture point",
          sorted(x["units"][0] for x in hs) == ["A1.2", "A1.3"] and g["A1.1"]["name"] == "VIL1 reserve A1.1"
          and V._d(g["A1.1"]["to"], PZ) < 5.0, [(x["name"], x.get("to")) for x in g.values()])   # orders on a 5 m grid
    gm = g.get("A1.4")
    check("missiles at the square behind a holder (within 60 m), a VIL1 missile group MS1 leaves alone",
          gm and gm["name"].startswith("VIL1 missiles square A1.4") and V._d(gm["to"], PZ) < 60.0
          and MC._vil4b_keeps(gm), gm)
    check("the plan is logged ('VIL4e: square entry holders ...')", any(x.startswith("VIL4e: square entry holders")
                                                                       for x in lg))
    # an enemy in contact at an entry: the holder fights; an enemy inside the square: the reserve attacks it
    x0 = [x for x in hs][0]
    near = {"E1.2": (x0["to"][0] + (x0["face"][0] - x0["to"][0]) * 0.1, x0["to"][1] + (x0["face"][1] - x0["to"][1]) * 0.1)}
    pos = dict(OWN, **{x0["units"][0]: tuple(x0["to"])})
    t.step(scene(14, own=pos, his=dict(HIS, **near, **{"E1.3": (PZ[0] + 15, PZ[1] + 25)})))
    g = vgroups(t)
    hu = x0["units"][0]
    rs = [x for x in g.values() if x["name"].startswith("VIL1 reserve ")]
    check("an enemy in contact at its entry: the holder fights it", g[hu]["name"].endswith(" fight")
          and g[hu]["target"] == "E1.2", g[hu])
    check("an enemy inside the square: the reserve attacks it", rs and rs[0].get("target") == "E1.3", rs)
    check("the mode stays (latched): still square holders", any(x["name"].startswith("VIL1 hold square ")
                                                                for x in g.values()))

    # ---------------------------------------------------------------- 3. a fallen holder: the spare takes the entry
    pos3 = {k: v for k, v in OWN.items() if k != hu}
    t.step(scene(16, own=pos3))
    g = vgroups(t)
    check("the holder %s fell: the spare takes its entry (logged)" % hu,
          sum(1 for x in g.values() if x["name"].startswith("VIL1 hold square ")) == 2
          and any(x.startswith("VIL4e: the holder %s of the" % hu) for x in lg), [x["name"] for x in g.values()])

    # ---------------------------------------------------------------- 4. enough holders: the gaps as before
    lg5 = []
    t5 = tactician(lg5)
    VS.VIL4E_ON = False
    t5.step(scene(12))
    old = [x["name"] for x in vgroups(t5).values()]
    check("switch off: the old gap holders, 4 of 6 gaps open (the game test bug)",
          any(x.startswith("VIL1 hold ") and " gap" in x for x in old)
          and any("open" in x and x.startswith("VIL1: gap holders") for x in lg5), old)
    VS.VIL4E_ON = True
    sf = {"src": "FORT1", "vil4e": None}
    check("FORT1 is left out (a fort has no houses)", VS.groups(t5, scene(12), sf, VM, [], set(), 12, []) is None)
    gf = [dict(gg) for gg in VM.gaps[:2]]
    m2 = V.VillageModel.__new__(V.VillageModel)
    m2.__dict__.update(VM.__dict__)
    m2.gaps = gf
    s2 = {"src": "VIL1"}
    free2 = [u for u in scene(12)["units"] if u["side"] == "A"]
    sc2 = scene(12, his={"E1.%d" % i: (-250 + 40 * i, -470) for i in (2, 3)})
    hold2 = [u for u in free2 if V.holder_rank(t5, u) is not None]
    ok2 = V.hold_check(t5, sc2, gf, hold2)
    check("3 holders for 2 gaps who pass the hold check (%s): no VIL4e (the gaps lead)" % ok2[1],
          ok2[0] and len(hold2) >= len(gf) and VS.groups(t5, sc2, s2, m2, [], set(), 12, free2) is None, ok2)

    # fix 07.12. (critic H2): re-checked every VIL4E_RECHECK_S; the switch is one-way (no flip-flop)
    OWN_T.update({"A1.%d" % i: ("Rom_Hastati", "inf") for i in range(5, 10)})
    own7 = dict({"A1.%d" % i: (PZ[0] - 60 + 15 * i, PZ[1]) for i in range(1, 10) if i != 4}, **{"A1.4": OWN["A1.4"]})
    lg7 = []
    t7 = tactician(lg7)
    t7.roles.update({"A1.%d" % i: "line1" for i in range(5, 10)})
    t7.step(scene(12, own=own7, his=HIS))
    first = sorted(x["name"] for x in vgroups(t7).values() if x["name"].startswith("VIL1 hold "))
    left = {k: v for k, v in own7.items() if k not in ("A1.5", "A1.6", "A1.7", "A1.8")}
    t7.step(scene(14, own=left, his=HIS))
    later = [x["name"] for x in vgroups(t7).values()]
    t7.step(scene(12 + VS.VIL4E_RECHECK_S, own=left, his=HIS))
    sq = [x["name"] for x in vgroups(t7).values()]
    trig = [x for x in lg7 if x.startswith("VIL4e: too few holders")]
    check("8 holders pass on the first tick (gap holders); 4 fall: gap holders until the re-check, then VIL4e "
          "switches to the square entries with one log line (critic H2)",
          first and all(" gap" in x for x in first) and not any("square" in x for x in later)
          and any(x.startswith("VIL1 hold square ") for x in sq) and len(trig) == 1, (first, later, sq, trig))
    t7.step(scene(30, own=own7, his=HIS))
    back = [x["name"] for x in vgroups(t7).values()]
    check("one-way: with 8 holders again 13 s later still the square entries, no second switch line",
          any(x.startswith("VIL1 hold square ") for x in back) and not any(" gap" in x for x in back)
          and len([x for x in lg7 if x.startswith("VIL4e: too few holders")]) == 1, back)

    # ---------------------------------------------------------------- 5. field unchanged, full step on and off
    def field(on):
        VS.VIL4E_ON = on
        lgx = []
        tx = tactician(lgx, kind=None)
        tx.step(scene(12))
        return json.dumps(sorted(tx.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)
    check("field battle: the switch changes nothing", field(True) == field(False))
    errs = []
    for on in (True, False):
        VS.VIL4E_ON = on
        lgy = []
        ty = tactician(lgy)
        for tk in range(12, 40, 4):
            ty.step(scene(tk))
        errs += [x for x in lgy if "error" in x.lower()]
    check("full Tactician.step over 7 ticks, switch on and off: no error line", not errs, errs[:3])
    check("switch default on", __import__("importlib").reload(VS).VIL4E_ON is True)
finally:
    VS.VIL4E_ON = True

if fails:
    print("RESULT vil4e: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4e: OK (0 errors)")
