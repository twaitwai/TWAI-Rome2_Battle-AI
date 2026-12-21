"""test_twai_vil4d.py - VIL4d: the village attack mode by settlement.6 (owner decision 07.12. through the orchestrator).
Mass when our men are at least the men of his whole garrison (every defender unit of the deployment, hidden ones too),
split over 2 to 3 gaps whose ways lead to his foot, from several sides, the heaviest on the main gap; quality (one gap)
only with fewer men; decided at the go, not at the first tick. Game test 20261207_011840 battle B: "they should have
found several ways to attack my units from all sides with heavy units like the hoplites, but all stood around" (men
2340 vs 132 counted from the first visible tick, quality through one gap). Real map roman_minor_city_c, types from
twai_units.json.
Start: python twai_dev\\tests\\test_twai_vil4d.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os

import twai_alone as AL
import twai_paths as P
import twai_tactics as T
import twai_village as V
import twai_bleedgo as BG
BG.BLG1_ON = False   # BLG1 pin 20.12.: a mode flip test drops the own men in one tick without melee (that would be a bleed); test_twai_blg1.py
V.VIL4D_UNITS_ON = False   # VIL4d fix pin 09.12.: this test measures the men rule; the unit rule: test_twai_vil4d_fix2.py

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
PIKE, HOP, HAST, ARCH, PRIN, LIB = ("Gre_Bronze_Shield_Pike", "Gre_Hoplites", "Rom_Hastati", "3c_Aux_Archers",
                                    "Rom_Principes_Early_Allied", "Car_Libyan_Spears")
OWN_T = {"A1.1": ("Rom_General", "cav", 100)}
OWN_T.update({"A1.%d" % i: (PIKE, "inf", 160) for i in (2, 3, 4)})
OWN_T.update({"A1.%d" % i: (HOP, "inf", 160) for i in (5, 6, 7)})
OWN_T.update({"A1.%d" % i: (HAST, "inf", 160) for i in range(8, 14)})
OWN_T.update({"A1.14": (ARCH, "ranged", 160), "A1.15": (ARCH, "ranged", 160)})   # 2340 men in all
FOOT = ["A1.%d" % i for i in range(2, 14)]
HEAVY = ["A1.%d" % i for i in range(2, 8)]
OWN = {u: (-160 + 25 * k, -470) for k, u in enumerate(sorted(OWN_T, key=lambda x: int(x.split(".")[1])))}
HIS = {"E1.%d" % i: (-170 + 12 * i, -200 + (i % 3) * 15) for i in range(1, 12)}  # 11 units of 145 men at the square


def unit(uid, x, z, typ, kind, men, vis=True):
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": vis, "ammo": 100 if kind == "ranged" else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, own=None, his=None, his_type=PRIN, his_men=145, hidden=(), own_men=None):
    own, his = own or OWN, his or HIS
    us = [unit(k, x, z, OWN_T[k][0], OWN_T[k][1], (own_men or {}).get(k, OWN_T[k][2])) for k, (x, z) in own.items()]
    us += [unit(k, x, z, his_type, "inf", his_men, k not in hidden) for k, (x, z) in his.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, kind="siege", own=None):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (-120.0, -470.0), (-124.0, -178.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.14": "missile", "A1.15": "missile"}
    t.roles.update({u: "line1" for u in FOOT})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": "attacker", "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if kind:
        V.state(t)["model"] = VM
    return t


def stages(t):
    """{gap: [uid]} of the VIL1 stage groups."""
    out = {}
    for g in t.last_groups:
        mt = AL.GAP_RE.match(g["name"])
        if mt and mt.group(1) == "VIL1" and mt.group(4) == "stage":
            out.setdefault(mt.group(2), []).append(mt.group(3))
    return out


def bear(p, c):
    return math.degrees(math.atan2(p[0] - c[0], p[1] - c[1]))


try:
    V.VIL4D_ON = True
    # ---------------------------------------------------------------- 1. 2340 men vs his 1595: mass on 2 to 3 gaps
    lg = []
    t = tactician(lg)
    t.step(scene(10, hidden=["E1.%d" % i for i in range(2, 12)]))   # first tick: one defender in sight
    s = V.state(t)
    sg = stages(t)
    check("2340 own men vs his garrison 1595 (10 of 11 hidden): mass, men counted from the whole garrison",
          s["amode"] == "mass" and s["men"] == (2340, 1595), (s["amode"], s["men"]))
    check("mass on 2 to 3 gaps, every gap with at least 2 melee units", 2 <= len(sg) <= 3
          and all(len(v) >= 2 for v in sg.values()) and sum(len(v) for v in sg.values()) == len(FOOT), sg)
    main = s["aplan"]["gaps"][0]
    st0 = scene(10)
    first = sorted(FOOT, key=lambda u: (0 if u in HEAVY else 1, -V._power(t, st0["by_id"][u]), u))[0]
    check("the heavy units (pikes, hoplites) stand on several gaps, the heaviest on the main gap",
          len({k for k, v in sg.items() if set(v) & set(HEAVY)}) >= 2 and first in sg[main]
          and all(len(set(v) & set(HEAVY)) >= 1 for v in sg.values()), (main, first, sg))
    gl = {g["name"]: g for g in VM.gaps}
    hc = V._mean(V._pos(e) for e in scene(10)["units"] if e["side"] == "E" and e["id"] == "E1.1") or VM.plaza
    bs = [bear(gl[k]["pt"], hc) for k in sg]
    sep = min(abs((a - b + 180) % 360 - 180) for i, a in enumerate(bs) for b in bs[i + 1:]) if len(bs) > 1 else 0
    check("the gap groups come from several sides (bearings from his foot at least 60 degrees apart)", sep >= 60.0,
          (sg.keys(), bs))
    wm = V._way_m(VM, hc)
    tot = [V._stage_m(s, k) + wm[k] for k in sg]
    check("arrival matched: a gap with a shorter way in stages farther out (stage + way within 80 m of each other)",
          max(tot) - min(tot) <= V.VIL4D_STAGE_ADD_MAX_M + 1.0 and any(V._stage_m(s, k) > V.VIL1_STAGE_M for k in sg)
          or len(set(round(x) for x in tot)) == 1, (tot, {k: V._stage_m(s, k) for k in sg}))
    check("the go waits for the side groups (march time), at least 60 s and at most 180 s",
          V.VIL1_STAGE_WAIT_S <= s["wait_s"] <= V.VIL4D_WAIT_MAX_S, s.get("wait_s"))
    check("the plan is logged once with ways, stages and units ('VIL4d: mass on N gaps')",
          sum(1 for x in lg if x.startswith("VIL4d: mass on")) == 1, [x for x in lg if "VIL4d" in x])
    check("every stage group name matches ALN1c's GAP_RE (ALN1c measures each gap group on its own)",
          all(AL.GAP_RE.match(g["name"]) for g in t.last_groups if g["name"].endswith(" stage")))
    # no go before the wait while the side groups march
    t.step(scene(10 + int(V.VIL1_STAGE_WAIT_S) + 5))
    check("no go at 65 s while the side groups march (old rule: go after 60 s)", not s["go"],
          [x for x in lg if "go at once" in x])
    t.step(scene(10 + int(s["wait_s"]) + 1))
    check("the go after the wait, logged with the wait", s["go"] and any(
        "all gap groups go at once (%d s waited)" % s["wait_s"] in x for x in lg), [x for x in lg if "go at" in x])

    # ---------------------------------------------------------------- 2. decided at the go
    lg2 = []
    t2 = tactician(lg2)
    t2.step(scene(10, his_type=LIB))
    s2 = V.state(t2)
    t2.step(scene(12, his_type=LIB, own_men=dict({u: 100 for u in FOOT}, **{"A1.14": 100, "A1.15": 100})))
    check("near equal men (1500 vs 1595, under the 10 % margin) before the go: the mode stays mass (no flip)",
          s2["amode"] == "mass" and not any("attack mode now" in x for x in lg2), (s2["amode"], s2["men"]))
    t2.step(scene(14, his_type=LIB, own_men={u: 60 for u in FOOT}))      # heavy losses before the go
    check("before the go the mode is decided anew: far fewer men, better quality: quality through one gap, new plan",
          s2["amode"] == "quality" and len(stages(t2)) == 1 and s2["t0"] == 14 and any(
              x.startswith("VIL4d: attack mode now quality") for x in lg2), (s2["amode"], s2["men"], stages(t2)))
    s2["go"] = True
    t2.step(scene(16, his_type=LIB))
    check("after the go the mode stays (no new plan)", s2["amode"] == "quality", s2["amode"])

    # ---------------------------------------------------------------- 3. quality only with fewer men
    own3 = {u: OWN[u] for u in ("A1.2", "A1.3", "A1.5", "A1.14")}
    lg3 = []
    t3 = tactician(lg3)
    t3.step(scene(10, own=own3, his_type=LIB, his_men=136, own_men={"A1.14": 120}))
    s3 = V.state(t3)
    check("600 own men vs 1500 with a high cost per man (%.2f): quality through one gap" % s3.get("cpm", 0),
          s3["amode"] == "quality" and s3["men"] == (600, 1496) and s3["cpm"] >= 1.25 and len(stages(t3)) == 1,
          (s3["amode"], s3["men"], stages(t3)))

    lg6 = []
    t6 = tactician(lg6)
    t6.step(scene(10, his_men=230))
    s6 = V.state(t6)
    check("fewer men (%d vs %d) without better quality (cost per man %.2f): quality through one gap (fix 07.12., "
          "critic M3: fewer men never split)" % (s6["men"][0], s6["men"][1], s6["cpm"]),
          s6["men"][0] < s6["men"][1] and s6["cpm"] < 1.25 and s6["amode"] == "quality" and len(stages(t6)) == 1,
          (s6["amode"], s6["men"], s6["cpm"]))

    # ---------------------------------------------------------------- 4. the old rule: switch off, FORT1
    lg4 = []
    t4 = tactician(lg4)
    t4.step(scene(10, his_type=LIB, his_men=145))
    s4 = V.state(t4)
    check("more men and better quality (cost per man %.2f): VIL4d gives mass" % s4["cpm"],
          s4["amode"] == "mass" and s4["cpm"] >= 1.25 and len(stages(t4)) >= 2, (s4["amode"], s4["cpm"]))
    V.VIL4D_ON = False
    lg5 = []
    t5 = tactician(lg5)
    t5.step(scene(10, his_type=LIB, his_men=145))
    check("switch off: the old rule, quality through one gap (the game test bug)",
          V.state(t5)["amode"] == "quality" and len(stages(t5)) == 1, (V.state(t5)["amode"], stages(t5)))
    V.VIL4D_ON = True
    sf = {"src": "FORT1", "amode": None, "go": False, "said": set()}
    check("FORT1 (and FORT2's in/out) keeps the old rule on the same numbers: quality",
          V.attack_mode(t5, scene(10, his_type=LIB, his_men=145), sf) == "quality")

    # ---------------------------------------------------------------- 5. level easy text, field, full step
    pl = V.local_plan(t4, scene(10, his_type=LIB, his_men=145))
    check("level easy local plan: 'mass on 2 to 3 gaps from several sides'",
          pl and "mass on 2 to 3 gaps from several sides" in pl["intent"], pl and pl["intent"])

    def field(on):
        V.VIL4D_ON = on
        lgx = []
        tx = tactician(lgx, kind=None)
        tx.step(scene(10, his={k: (x, z - 300) for k, (x, z) in HIS.items()}))
        return json.dumps(sorted(tx.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)
    check("field battle: the switch changes nothing", field(True) == field(False))
    errs = []
    for on in (True, False):
        V.VIL4D_ON = on
        lgy = []
        ty = tactician(lgy)
        for tk in range(10, 40, 4):
            ty.step(scene(tk))
        errs += [x for x in lgy if "error" in x.lower()]
    check("full Tactician.step over 8 ticks, switch on and off: no error line", not errs, errs[:3])
    check("switch default on", __import__("importlib").reload(V).VIL4D_ON is True)
finally:
    V.VIL4D_ON = True

if fails:
    print("RESULT vil4d: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4d: OK (0 errors)")
