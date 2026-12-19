"""test_twai_vilcity.py - CTY1 fix, SB1 fix, RG1 fix, RGL1 fix, SN3a fix 09.12. (owner decision 09.12.): the walled-city
defence modules in the village defence (twai_vilcity lends the village model: CTY1 board, CTY1b choice, SB1 hold, RG1
rear cover with RGL1, SN3a/SN5a street cavalry). Real map roman_minor_port_b minor_b; the reference situation is the
owner's game test 20261208_140208 (the AI defends, 11 gaps, VIL4e holds the 4 square street entries with A1.4 East,
A1.5 Northeast, A1.6 Northwest, A1.7 Southwest). Start: python twai_dev\\tests\\test_twai_vilcity.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os

import twai_blockhold as SB
import twai_cavdefence as CD
import twai_citycmd as CTY
import twai_citycounter as CB
import twai_paths as P
import twai_rearguard as RG
import twai_rearlend as RGL
import twai_streetcav as SC
import twai_streetcav2 as SC2
import twai_tactics as T
import twai_vilcity as VC
import twai_village as V
import twai_vilsquare as VS
import twai_vilthreat as VT

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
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
GAP = {g["name"]: g for g in VM.gaps}
SW = {"CTY1_VIL_ON": CTY, "CTY1B_VIL_ON": CB, "SB1_VIL_ON": SB, "RG1_VIL_ON": RG, "RGL1_VIL_ON": RGL,
      "SN3A_VIL_ON": SC, "CD_VIL_ON": CD}
TYPES = {"A1.1": ("Ita_Noble_Cav", "cav"), "A1.2": ("Rom_Equites", "cav"), "E1.1": ("Rom_General", "cav")}
WATCH = ("CTY1", "Rear guard", "Street cav", "SB1:", "RGL1")


def unit(uid, x, z, men=150):
    typ, kind = TYPES.get(uid, ("Gre_Hoplites" if uid[0] == "A" else "Rom_Hastati", "inf"))
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": None,
            "general": uid in ("A1.1", "E1.1"), "gen_set": True, "width": None, "hidden": False, "under_fire": False,
            "range": None, "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, x, z) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def tactician(logs, vil4e=True, mode="hold", kind="siege"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (PZ[0], PZ[1]), (300.0, -170.0)
    t.plan = {"intent": "Local plan (village, VIL1): stay.", "posture": "defend", "min_reserve": 0}
    t.roles = {"A1.1": "general"}
    t.phase, t.phase_since, t.step_since = "engage", 0, 0
    t.battle = {"kind": kind, "ai": "defender", "battle_type": "settlement_unfortified" if kind == "siege" else "land"}
    t.gabil.avail = {}
    t.gabil.known = True
    s = V.state(t)
    s["model"] = VM
    s["vil4e_latch"] = vil4e
    s["mode"], s["ratio"] = mode, 0.6                 # 20261208_140208: 39:61, VIL1 holds
    t.verdict.level = "even"
    t.verdict.update = lambda *a, **k: t.verdict.level
    t.fatigue.level = lambda uid, default=None: 0.0
    return t


ENT = {x["name"]: x for x in VS.entries(T.Tactician(DB), scene(1, {}), {}, VM)}
BASE = {"A1.1": PZ, "A1.2": (PZ[0] - 20, PZ[1] - 20), "A1.4": ENT["East street"]["slot"],
        "A1.5": ENT["Northeast street"]["slot"], "A1.6": ENT["Northwest street"]["slot"],
        "A1.7": ENT["Southwest street"]["slot"]}
FAR = {"E1.50": (PZ[0] + 600, PZ[1] - 400)}
SOUTH = (GAP["South gap"]["pt"][0], GAP["South gap"]["pt"][1] - 10)
ES = ENT["East street"]["slot"]


def run(t, pos, n=1, t0=10):
    st = None
    for i in range(n):
        st = scene(t0 + i, pos)
        t.step(st)
    return st


def errors(lg):
    return [x for x in lg if "error" in x.lower() and any(k in x for k in WATCH + ("VIL1", "VIL4"))]


def watched(lg):
    return [x for x in lg if any(x.startswith(k) or (" " + k) in x[:40] for k in WATCH)]


try:
    # ---- A. the village view and the scope
    g = GAP["South gap"]
    p30 = V._add(g["pt"], g["out"], 30.0)
    p300 = V._add(g["pt"], g["out"], 300.0)
    vw = VC.View(VM)
    check("view: 30 m outside the South gap is at the village (any gap, no wall), the ring polygon says outside; "
          "300 m out is not", vw.is_inside(*p30) is True and VM.is_inside(*p30) is False and vw.is_inside(*p300) is False,
          (vw.is_inside(*p30), VM.is_inside(*p30), vw.is_inside(*p300)))

    lg = []
    t = tactician(lg)
    st = run(t, dict(BASE, **FAR), 3)
    inner = {}
    with VC.scope(t, True, st) as ok:
        inner = {"ok": ok, "city": type(t.city).__name__, "roles": dict(t.siege_roles), "in": VC.inside(t)}
    try:
        with VC.scope(t, True, st):
            raise ValueError("boom")
    except ValueError:
        pass
    check("scope: a village defence lends a View and the village roles, both restored after the call and after an "
          "error; tac.city is None after full steps (no leak)",
          inner["ok"] and inner["city"] == "View" and inner["roles"] and inner["in"] and t.city is None
          and t.siege_roles == {} and not VC.inside(t), (inner, t.city, t.siege_roles))
    walled = T.Tactician(DB)
    fake = object()
    walled.city = fake
    walled.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_major"}
    with VC.scope(walled, True, st) as ok_w:
        same = walled.city is fake
    lf = []
    tf = tactician(lf, kind="land")
    with VC.scope(tf, True, st) as ok_f:
        pass
    with VC.scope(t, False, st) as ok_off:
        off_city = t.city
    tfield = tactician([], mode="field")
    check("scope is a no-op in a walled siege (tac.city kept), a field battle, with the switch off and when VIL1 "
          "fights in the field", not ok_w and same and not ok_f and tf.city is None and not ok_off
          and off_city is None and VC.model(tfield) is None, (ok_w, same, ok_f, ok_off, VC.model(tfield)))

    # ---- B. roles and cover (VIL4e: the square entry holders of 20261208_140208)
    r = VC.roles(t, st)
    check("VIL4e roles: A1.4 to A1.7 'square', the general 'general', the rider 'cav'; RGL1 never lends a 'square' "
          "holder (VIL4h lends those to H4)", all(r.get(x, ("",))[0] == "square" for x in ("A1.4", "A1.5", "A1.6", "A1.7"))
          and r.get("A1.1", ("",))[0] == "general" and r.get("A1.2", ("",))[0] == "cav"
          and "square" not in RGL.RGL1_ROLES, r)
    cov = VC.cover(t)
    check("cover: every one of the 11 gaps is covered by the holder of the entry its ways end through (South gap: "
          "A1.7, West gap: A1.6)", set(cov) == set(GAP) and cov["South gap"] == ["A1.7"] and cov["West gap"] == ["A1.6"],
          cov)

    # gap holder mode: VIL4e off (pinned), one hoplite per gap
    VS.VIL4E_ON = False   # CTY1 fix 09.12.: the gap holder mode of VIL1 (VIL4e pinned off for this part only)
    VT.VIL6_ON = False   # VIL6 (17.12.): this part tests the old one-holder-per-gap deal (VIL6: test_twai_vil6)
    lg2 = []
    t2 = tactician(lg2, vil4e=False)
    GP = {"A1.%d" % (20 + i): V._add(x["pt"], x["out"], -V.VIL1_HOLD_IN_M) for i, x in enumerate(VM.gaps)}
    st2 = run(t2, dict(GP, **{"A1.1": PZ, "A1.2": (PZ[0] - 20, PZ[1] - 20)}, **FAR), 3)
    plan = (V.state(t2).get("hplan") or {}).get("plan") or {}
    planned = {x for v in plan.values() for x in v}
    with VC.scope(t2, True, st2):
        bl = {u["id"] for b in RG.blockades(t2, st2) for u in b}
        r2 = dict(t2.siege_roles)
    check("gap mode: every VIL1 gap holder is a blockade unit of RG1 (role 'block', lendable by RGL1)",
          len(planned) >= 10 and bl == planned and all(r2[x][0] == "block" for x in planned)
          and "block" in RGL.RGL1_ROLES, (len(planned), sorted(planned - bl)))
    open_gap = next(k for k, v in plan.items() if not v)
    og = GAP[open_gap]
    run(t2, dict(GP, **{"A1.1": PZ, "A1.2": (PZ[0] - 20, PZ[1] - 20), "E1.2": V._add(og["pt"], og["out"], 10.0)}),
        6, t0=20)
    b2 = CTY.board(t2)
    s2 = next((x for x in (b2 or {}).get("sectors", []) if x["name"] == open_gap), {})
    check("gap mode: an enemy at the one gap without a holder (%s) is a rear threat, goal 'cover the rear'" % open_gap,
          s2.get("rear") is True and b2["goal"]["goal"] == "cover the rear", (s2, b2 and b2["goal"]))
    VS.VIL4E_ON = True

    # ---- C. the CTY1 board on the whole ring
    b = CTY.board(t)
    gaps = {x["name"] for x in b["sectors"] if x.get("kind") == "gap"} if b else set()
    check("board after a full step: defence side, one sector per gap of the ring (all 11, also the quiet ones)",
          b is not None and b["side"] == "defence" and gaps == set(GAP), (b and b["side"], sorted(gaps)))
    check("board goal without an enemy at the village: 'hold the ring', no wall word in any CTY1 line",
          b["goal"]["goal"] == "hold the ring" and not [x for x in lg if x.startswith("CTY1") and "wall" in x],
          (b["goal"], [x for x in lg if "wall" in x][:2]))
    run(t, dict(BASE, **{"E1.2": SOUTH}), 3, t0=20)
    b = CTY.board(t)
    s_s = next(x for x in b["sectors"] if x["name"] == "South gap")
    check("enemy at the far South gap, the Southwest street holder A1.7 on its way: covered, no rear threat, goal "
          "'hold the square' (VIL4e)", s_s["foes"] == ["E1.2"] and s_s["rear"] is False
          and b["goal"]["goal"] == "hold the square", (s_s, b["goal"]))
    p_no7 = dict(BASE)
    p_no7.pop("A1.7")
    lg.clear()
    run(t, dict(p_no7, **{"E1.2": SOUTH}), 7, t0=30)   # the sector line after CTY1_HOLD_S
    b = CTY.board(t)
    s_s = next(x for x in b["sectors"] if x["name"] == "South gap")
    check("the same enemy with A1.7 gone: the South gap is a rear threat (no holder on its way), goal 'cover the "
          "rear' and a 'rear yes' sector line", s_s["rear"] is True and b["goal"]["goal"] == "cover the rear"
          and any("sector South gap" in x and "rear yes" in x for x in lg), (s_s, b["goal"]))

    # ---- D. RG1 rear cover: an intruder inside behind the East street holder, a free hoplite near the square
    lg3 = []
    t3 = tactician(lg3)
    run(t3, dict(BASE, **FAR), 2)
    pin = dict(BASE, **{"A1.9": (PZ[0] - 10, PZ[1] + 10), "E1.3": (ES[0] + 12, ES[1]), "E1.4": (PZ[0] + 5, PZ[1] - 25)})
    run(t3, pin, 6, t0=40)
    gr = {x: grp for grp in t3.last_groups for x in grp["units"]}
    check("RG1 in the village: the intruder E1.4 is behind the blockade and the free hoplite A1.9 blocks the street",
          any(x.startswith("Rear guard: E1.4") and "behind the blockade" in x for x in lg3)
          and gr["A1.9"]["name"].startswith("Rear guard"), ([x for x in lg3 if "Rear guard" in x][:3], gr["A1.9"]))
    stg = scene(70, dict(pin, **{"E1.20": (PZ[0] - 60, PZ[1] + 40)}))
    E1_20 = dict(stg["by_id"]["E1.20"], type="Rom_Equites", kind="cav")
    stg["by_id"]["E1.20"] = E1_20
    stg["units"] = [E1_20 if x["id"] == "E1.20" else x for x in stg["units"]]
    gin = [{"name": "IR1 A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.4"}]
    with VC.scope(t3, True, stg):
        g_ir = CD.gate(t3, stg, [], [dict(x) for x in gin], set())
        g_v1 = CD.gate(t3, stg, [], [dict(gin[0], name="VIL1 riders A1.2 on E1.4")], set())
        g_cv = CD.gate(t3, stg, [], [dict(gin[0], target="E1.20")], set())
    check("SN5a gate in the village: another source's rider attack on the free foot E1.4 becomes a lurk; VIL1's "
          "force-checked strike and a rider-against-rider attack (VIL3's CMD4/CH1) pass",
          g_ir[0]["name"].startswith("Street cav") and g_v1[0]["name"].startswith("VIL1 riders")
          and g_cv[0]["target"] == "E1.20", (g_ir, g_v1, g_cv))

    # ---- E. SB1: a village blockade holds instead of rescuing another holder against superiority
    lg4 = []
    t4 = tactician(lg4)
    run(t4, dict(BASE, **FAR), 2)
    crowd = dict(BASE, **{"E1.3": (ES[0] + 10, ES[1]), "E1.5": (ES[0] + 25, ES[1] + 15), "E1.6": (ES[0] + 25, ES[1] - 15),
                          "E1.7": (ES[0] + 40, ES[1]), "E1.8": (ES[0] + 35, ES[1] + 30), "E1.9": (ES[0] + 35, ES[1] - 30)})
    st4 = scene(40, crowd)
    foes4 = [x for x in st4["units"] if x["side"] == "E"]
    h_on = SB.holds(t4, st4, st4["by_id"]["A1.5"], st4["by_id"]["E1.3"], foes4, "Claude's attack")
    SB.SB1_VIL_ON = False
    h_off = SB.holds(t4, scene(41, crowd), st4["by_id"]["A1.5"], st4["by_id"]["E1.3"], foes4, "Claude's attack")
    SB.SB1_VIL_ON = True
    check("SB1: Claude's attack on E1.3 (fights A1.4) does not take A1.5 from its entry under superiority; "
          "SB1_VIL_ON off: old behaviour (leaves)", h_on is True and h_off is False
          and any(x.startswith("SB1: A1.5 holds the blockade") for x in lg4), (h_on, h_off, lg4[-2:]))

    # ---- F. SN3a: the street cavalry finds a street way in the village
    n1, n8 = tuple(VM.nodes[1]["c"]), tuple(VM.nodes[8]["c"])
    k = 15.0 / math.hypot(n8[0] - PZ[0], n8[1] - PZ[1])
    pin8 = (n8[0] + (PZ[0] - n8[0]) * k, n8[1] + (PZ[1] - n8[1]) * k)
    st5 = scene(50, dict(BASE, **{"A1.2": n1, "E1.3": n8, "A1.9": pin8}))
    with VC.scope(t, True, st5):
        rt, why = SC.plan_route(t, st5, st5["by_id"]["A1.2"], st5["by_id"]["E1.3"], st5["by_id"]["A1.9"])
    check("SN3a: a rider at knot n1 finds a street way into the rear of E1.3, pinned by A1.9 at knot n8",
          rt is not None and rt["names"].startswith("n1") and rt["L"] > 0, why)
    calls = []
    old_end = SC2.endgame
    SC2.endgame = lambda *a, **k: calls.append(1) or a[5]
    try:
        run(t3, pin, 2, t0=60)
    finally:
        SC2.endgame = old_end
    check("SN3c's endgame general ride never starts in a village (VIL4h (d) and VIL5 own the general's hammer)",
          not calls, len(calls))

    # ---- G. CTY1b's counter-attack choice in the village (CTY1B_ON off by default)
    lg6 = []
    t6 = tactician(lg6)
    run(t6, dict(BASE, **FAR), 2)
    cut = dict(BASE, **{"A1.9": (PZ[0] - 10, PZ[1] + 10), "A1.10": (PZ[0] - 15, PZ[1] + 5), "E1.4": (PZ[0] + 15, PZ[1] - 60)})
    run(t6, cut, 3, t0=50)
    no_cb = not [x for x in lg6 if x.startswith("CTY1b")]
    CB.CTY1B_ON = True
    try:
        run(t6, cut, 3, t0=60)
    finally:
        CB.CTY1B_ON = False
    gr6 = {x: grp for grp in t6.last_groups for x in grp["units"]}
    lent = (CTY.board(t6) or {}).get("counter") or {}
    check("CTY1b in the village: off by default nothing; on: the board lends VIL1 reserves against the cut off E1.4 "
          "and a lent VIL1 reserve attacks it", no_cb and any(x.startswith("CTY1b: counter-attack") for x in lg6)
          and lent.get("target") == "E1.4" and any(gr6[x].get("target") == "E1.4" for x in lent.get("lent", ())),
          (no_cb, lent, [x for x in lg6 if "CTY1b" in x][:2]))

    # ---- H. switches off = old behaviour; defaults; no errors
    def trace(switch_off, identity=False):
        lgx = []
        tx = tactician(lgx)
        old = {k: getattr(m, k) for k, m in SW.items()}
        fin = VC.finish
        if switch_off:
            for k, m in SW.items():
                setattr(m, k, False)
        if identity:
            VC.finish = lambda tac, st, foes, groups, used, on=True: groups
        out = []
        try:
            for i, p in enumerate([dict(BASE, **FAR)] * 2 + [dict(BASE, **{"E1.2": SOUTH})] * 2 + [pin] * 4
                                  + [dict(p_no7, **{"E1.2": SOUTH})] * 3):
                tx.step(scene(100 + i, p))
                out.append(json.dumps(tx.last_groups, sort_keys=True, default=str))
        finally:
            for k, m in SW.items():
                setattr(m, k, old[k])
            VC.finish = fin
        return out, lgx, tx
    off, lgo, to = trace(True)
    ident, _lgi, _ti = trace(False, identity=True)
    on, lgn, _tn = trace(False)
    check("all *_VIL_ON off: every tick's groups are those of a step without the village hook, no CTY1, rear guard, "
          "street cav, SB1 or RGL1 line, no board", off == ident and not watched(lgo) and CTY.board(to) is None,
          ([i for i, (a, c) in enumerate(zip(off, ident)) if a != c][:3], watched(lgo)[:3]))
    check("switches on: the same ticks differ (the hook acts) and every village switch defaults on",
          on != ident and all(getattr(m, k) is True for k, m in SW.items()),
          {k: getattr(m, k) for k, m in SW.items()})
    check("no CTY1 / SB1 / RG1 / RGL1 / street cav / VIL1 error in any run",
          not errors(lg + lg2 + lg3 + lg4 + lg6 + lgn + lgo), errors(lg + lg2 + lg3 + lg4 + lg6 + lgn + lgo)[:3])
    tfl = tactician([], kind="land")
    gs = [{"name": "x", "units": ["A1.4"], "task": "halt"}]
    check("field battle: the hook returns the groups unchanged (same object)",
          VC.finish(tfl, scene(1, BASE), [], gs, set()) is gs and tfl.city is None)
except Exception as ex:  # noqa
    import traceback
    traceback.print_exc()
    fails.append("exception %s" % ex)

print("RESULT vilcity: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
raise SystemExit(len(fails))
