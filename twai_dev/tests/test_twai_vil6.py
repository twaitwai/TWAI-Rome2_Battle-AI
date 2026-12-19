"""test_twai_vil6.py - VIL6 (owner 17.12., design VILGAP_1712): village gap holders by the direction he comes from.
Scene of the game test 20261217_115610 (nordic_city_b minor map, tick 16 positions of twai_heights_log: his whole army
north of the village, our units spread over the northern half). Without that map dump (Rome II) the same checks run on
roman_minor_city_c with his army 230 m north of the North gap and our units 60 to 100 m inside the gaps (same file, both repos). Hot gaps by his arrival, more holders there, the closest fit,
a watcher on the quiet gaps, a quiet gap that becomes threatened gets a holder at the re-check, switch off = the old deal,
FORT1 and the attack side unchanged, BF1 and H4 leave a VIL1 holder alone (VIL4F_BF1_ON). VIL6b is off in this file (own test).
Start: python twai_dev\\tests\\test_twai_vil6.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import glob
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_lrkinds as LK  # noqa: E402
import twai_relief2 as R2  # noqa: E402
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402
import twai_vilsquare as VS  # noqa: E402
import twai_vilthreat as VT  # noqa: E402
import twai_vilway as VW  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


NORDIC = any(x[0].endswith("nordic_city_b") for x in V.minor_maps(PF.KARTEN))
MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("nordic_city_b" if NORDIC else "roman_minor_city_c")][0]
VM = V.load(PF.KARTEN, *MAP)
SP, SW, AR = "Rom_Hastati", "3c_Ala_Alani_Swordsmen", "3c_Aux_Archers"
G0 = {g["name"]: g for g in VM.gaps}


def inside(gn, d, lat=0.0):
    g = G0[gn]
    return (g["pt"][0] - g["out"][0] * d - g["out"][1] * lat, g["pt"][1] - g["out"][1] * d + g["out"][0] * lat)


if NORDIC:   # game test 20261217_115610, tick 16
    OWN = {"A1.1": ("Rom_General", 128.5, -17.7), "A1.2": (SP, 322.3, -5.3), "A1.3": (SP, 139.1, -59.5),
           "A1.6": (SW, 53.8, -127.3), "A1.7": (SW, 333.4, -104.5), "A1.9": (AR, 488.7, -107.6),
           "A1.11": (AR, 327.2, -192.9), "A1.14": (SP, 361.0, -72.1), "A1.15": (SP, 241.5, -16.9)}
    HIS = {"E1.1": (221.7, 229.2), "E1.2": (169.8, 223.0), "E1.3": (299.5, 234.0), "E1.4": (148.1, 221.2), "E1.5": (226.5, 254.5),
           "E1.6": (275.8, 233.7), "E1.7": (124.3, 221.0), "E1.8": (250.2, 231.6), "E1.9": (98.7, 218.8), "E1.10": (196.2, 227.0),
           "E1.11": (150.2, 236.2), "E1.12": (326.3, 225.9), "E1.13": (91.6, 231.3), "E1.14": (265.4, 245.9), "E1.15": (34.7, 211.3),
           "E1.16": (148.9, 195.9), "E1.17": (215.5, 201.5), "E1.18": (194.2, 251.4)}
    HOT, TURN, FIRST = {"North gap", "Northeast gap"}, "West gap 2", "A1.3"
else:        # Rome II: roman_minor_city_c, his block of 18 north of the North gap, ours inside the northern gaps
    OWN = {"A1.1": ("Rom_General", VM.plaza[0], VM.plaza[1]), "A1.2": (SP,) + inside("Northeast gap", 60),
           "A1.3": (SP,) + inside("North gap", 70), "A1.6": (SW,) + inside("Northwest gap", 60), "A1.7": (SW,) + inside("Southeast gap", 60),
           "A1.9": (AR,) + inside("East gap", 80), "A1.11": (AR,) + inside("Southeast gap", 90), "A1.14": (SP,) + inside(
               "Northwest gap", 70, 30), "A1.15": (SP,) + inside("North gap", 100, 40)}
    _c = (G0["North gap"]["pt"][0] + G0["North gap"]["out"][0] * 230, G0["North gap"]["pt"][1] + G0["North gap"]["out"][1] * 230)
    # VIL7 pin (owner 17.12., VILGAP2: each foot unit counts only for the post it reaches first): his block is 70 m between units (was 40) so the posts he reaches first stay North, Northwest, Northeast
    HIS = {"E1.%d" % (i + 1): (_c[0] - 160 + 70 * (i % 9), _c[1] + 25 * (i // 9)) for i in range(18)}
    HOT, TURN, FIRST = {"North gap", "Northwest gap", "Northeast gap"}, "Southwest gap", "A1.3"
GAPS = [g["name"] for g in VM.gaps]


def world(his=None, battle=None, src=None):
    """(tactician, state, own units, his units) of the scene; VIL1's state has the model."""
    own = [PF.un(k, v[0], v[1], v[2], men=160) for k, v in OWN.items()]
    for u in own:
        u["general"] = u["id"] == "A1.1"
    foes = [PF.un(k, SP, p[0], p[1], men=160) for k, p in (his or HIS).items()]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.battle = battle or {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    s = V.state(t)
    s["model"] = VM
    if src:
        s["src"] = src
    return t, PF.mkst(own + foes, 16), [u for u in own], foes, lg, s


def walk(u, g):
    return V._d(V._pos(u), g["pt"])


def post(r, name):
    return next(g for g in r[0] if g["name"] == name)


VW.VIL6B_ON = False
VT.VIL6_ON = True
t, st, own, foes, lg, s = world()
r = V.assign_holders(t, st, VM.gaps, own, s)
ranked, plan, rest = r
ids = {k: [u["id"] for u in v] for k, v in plan.items()}
mv, his = VT.movers(t, st, VM)
arr = {g["name"]: VT.arrival(VM, mv, g)[0] for g in VM.gaps}
hot = s["vil6"]["hot"]

# 1. the shape and the hot gaps
check("the map has six gaps, a North gap and the gap the re-check test turns hot", len(GAPS) == 6 and "North gap" in GAPS and TURN in GAPS, GAPS)
check("same return shape: (ranked gaps, {gap: [units]}, rest units)",
      isinstance(r, tuple) and len(r) == 3 and [g["name"] for g in ranked] == list(plan) and all(
          isinstance(u, dict) for v in plan.values() for u in v) and all(isinstance(u, dict) for u in rest))
check("the gaps on his side are hot (game test: North and Northeast), the others quiet", hot == HOT, (hot, arr))
check("the hot gaps rank first, in his arrival order", [g["name"] for g in ranked[:len(HOT)]] == sorted(HOT, key=lambda k: arr[k]),
      [g["name"] for g in ranked])
check("a quiet gap is hot only when he is 30 s later: East is " + str(round(arr["East gap"] - min(arr.values()))) + " s later",
      all(arr[k] > min(arr.values()) + VT.VIL6_HOT_S for k in GAPS if k not in hot))
check("a hot gap has more than one holder (spears and swords may be the second one)",
      len(ids["North gap"]) >= 2 and all(V.holder_rank(t, u) >= 2 for k in hot for u in plan[k]) and all(
          len(ids[k]) >= 1 for k in hot), ids)
check("more holders on the two hot gaps than on the four quiet gaps",
      sum(len(ids[k]) for k in hot) > sum(len(ids[k]) for k in GAPS if k not in hot), ids)
check("a quiet gap gets one watcher at most", all(len(ids[k]) <= 1 for k in GAPS if k not in hot), ids)
check("the walk decides: A1.3 (70 m from North) holds North, not a far gap", FIRST in ids["North gap"] and
      walk(next(u for u in own if u["id"] == FIRST), post(r, "North gap")) < 80, ids)
by = {u["id"]: u for u in own}
placed = {x: k for k, v in ids.items() for x in v}


def swap_ok(x):
    """True when unit x walks at most 150 m, or no other unit would reach that post within 150 m (a closer fit)."""
    g = post(r, placed[x])
    if walk(by[x], g) <= VT.VIL6_WALK_MAX_M:
        return True
    for w in own:
        if w["id"] == x or V.holder_rank(t, w) is None or walk(w, g) > VT.VIL6_WALK_MAX_M:
            continue
        if w["id"] not in placed or walk(by[x], post(r, placed[w["id"]])) <= VT.VIL6_WALK_MAX_M:
            return False
    return True


check("no holder walks over 150 m when a closer fit exists (swap test)", all(swap_ok(x) for x in placed),
      {x: round(walk(by[x], post(r, k))) for x, k in placed.items()})
check("no missile unit watches a gap farther than 150 m away (hard cap)", all(
    V.holder_rank(t, by[x]) is not None or walk(by[x], post(r, k)) <= VT.VIL6_WALK_MAX_M for x, k in placed.items()), placed)
check("the general is no holder, no holder twice, the spare stays one unit (common.10)",
      "A1.1" not in placed and len(placed) == len(set(placed)) and len(rest) == 1, (placed, [u["id"] for u in rest]))
check("VIL6: log line names hot and quiet gaps", any(x.startswith("VIL6: hot: North gap") and "| quiet:" in x for x in lg), lg)

# 2. switch off, FORT1, no state: the old deal exactly
VT.VIL6_ON = False
old = V.assign_holders(t, st, VM.gaps, own, s)
none = V.assign_holders(t, st, VM.gaps, own)
VT.VIL6_ON = True
oid = lambda x: ({k: [u["id"] for u in v] for k, v in x[1].items()}, [g["name"] for g in x[0]], [u["id"] for u in x[2]])
check("switch off: the old deal (one holder per gap in his distance order, no hot gaps)", oid(old) == oid(none) and
      all(len(v) <= 1 for v in old[1].values()) and sum(len(v) for v in old[1].values()) == 5 and oid(old) != oid(r) and len(old[1]["North gap"]) == 1, oid(old))
tf, stf, ownf, _f, _l, sf = world(src="FORT1")
check("FORT1 state: the old deal", oid(V.assign_holders(tf, stf, VM.gaps, ownf, sf)) == oid(old) and "vil6" not in sf)
te, ste, owne, _fe, _le, se = world(his={"E1.1": (0.0, 0.0)})
ste["units"] = [u for u in ste["units"] if u["side"] == "A"]   # none of his units is known: the model's attacker zone (north)
rz = V.assign_holders(te, ste, VM.gaps, owne, se)
zone_dir = bool(VT.movers(te, ste, VM)[0])
check("hidden start: the attacker zone of the model gives the direction when it lies outside the village, else the old deal",
      ("zone" in _le[0] and "vil6" in se and len(se["vil6"]["hot"]) >= 1) if zone_dir else (oid(rz) == oid(V.assign_holders(
          te, ste, VM.gaps, owne)) and "vil6" not in se), (se.get("vil6"), _le))

# 3. hold_check and the VIL4e count see only the hot gaps
check("hold_check counts the hot gaps only", ("of %d gaps" % len(HOT)) in V.hold_check(t, st, VM.gaps, VT.hot_units(t, s, plan))[1],
      V.hold_check(t, st, VM.gaps, VT.hot_units(t, s, plan)))
check("a gap list that is not VIL1's own model list is not filtered", len(VT.only_hot(t, list(VM.gaps))) == 6)
s["hplan"] = {"ranked": [g["name"] for g in ranked], "lost": set(), "plan": {k: list(v) for k, v in ids.items()}}
gh = VS._holder_gaps(t, st, s, VM, own)
check("VIL4e's holder count has the hot gaps' holders only", {k for _u, k in gh} <= hot and len(gh) == sum(len(ids[k]) for k in hot), gh)

# 4. a quiet gap becomes hot: the re-check sends a holder
t2, st2, own2, foes2, lg2, s2 = world()
V._holder_plan(t2, st2, s2, VM, own2, foes2)
hp = s2["hplan"]
check("the first plan is VIL6's (the quiet gap has no holder)", not hp["plan"][TURN] and "vil6" in s2, hp["plan"])
HIS2 = dict(HIS, **{"E1.15": (G0[TURN]["pt"][0] + G0[TURN]["out"][0] * 40, G0[TURN]["pt"][1] + G0[TURN]["out"][1] * 40)})   # one of his foot walks up to it
fo = [PF.un(k, SP, p[0], p[1], men=160) for k, p in HIS2.items()]
st3 = PF.mkst(own2 + fo, 40)
V._holder_plan(t2, st3, s2, VM, own2, fo)
check("a quiet gap he reaches before the nearest holder can come turns hot and gets a holder",
      TURN in s2["vil6"]["hot"] and len(hp["plan"][TURN]) == 1, (s2["vil6"]["hot"], hp["plan"]))
check("the turn is logged once with his unit and the holder's walk", sum("the %s turns hot" % TURN in x for x in lg2) == 1
      and any("E1.15 reaches it" in x for x in lg2), lg2)
V._holder_plan(t2, PF.mkst(own2 + fo, 42), s2, VM, own2, fo)
check("the re-check runs every VIL4E_RECHECK_S: nothing is sent twice", len(hp["plan"][TURN]) == 1 and sum(
    "the %s turns hot" % TURN in x for x in lg2) == 1 and s2["vil6"]["next"] == 45)
check("the hot posts grew by the turned gaps (hold_check and VIL4e count them now)", len(VT.only_hot(t2, VM.gaps)) == len(
    s2["vil6"]["hot"]) and TURN in [g["name"] for g in VT.only_hot(t2, VM.gaps)])
check("the hot gaps keep a holder after the re-check, nobody is planned twice", all(
    len(hp["plan"][k]) >= 1 for k in HOT) and len({x for v in hp["plan"].values() for x in v}) == sum(
        len(v) for v in hp["plan"].values()), hp["plan"])

# 5. LR1 re-deal: the same shape
t5, st5, own5, foes5, lg5, s5 = world()
V._holder_plan(t5, st5, s5, VM, own5, foes5)
before = {k: list(v) for k, v in s5["hplan"]["plan"].items()}
res = LK._redeal(t5, st5, s5, "village")
hp5 = s5["hplan"]
check("LR1 re-deal: runs and gives the same shape ({'ranked', 'lost', 'plan'}, every ranked name in the plan)",
      set(hp5) == {"ranked", "lost", "plan"} and all(k in hp5["plan"] for k in hp5["ranked"]) and isinstance(res, dict), (hp5, res))
check("LR1 re-deal deals by VIL6: the hot gaps keep their holders", len(hp5["plan"]["North gap"]) >= 2 and
      not hp5["plan"][TURN] and [g["name"] for g in V._holder_plan(t5, st5, s5, VM, own5, foes5)[0]][:2] == hp5["ranked"][:2])

# 6. the attack side and the walled siege do not use the deal
users = sorted(os.path.basename(f) for f in glob.glob(os.path.join(os.path.dirname(V.__file__), "twai_*.py"))
               if "assign_holders(" in open(f, encoding="utf-8").read())
check("assign_holders is called by the defence only (village, VIL4e, LR1, VIL6)",
      users == ["twai_lrkinds.py", "twai_village.py", "twai_vilsquare.py", "twai_vilthreat.py"] or set(users) <= {
          "twai_lrkinds.py", "twai_village.py", "twai_vilsquare.py", "twai_vilthreat.py", "twai_fort.py"}, users)

# 7. the guard: BF1 and H4 leave a VIL1 holder alone
check("a live VIL1 gap holder is taken for the plan (holder_taken)", V.holder_taken(t2, FIRST) and not V.holder_taken(
    t2, "A1.1"))
V.VIL4F_BF1_ON = False
check("holder_taken: switch VIL4F_BF1_ON off = no guard", not V.holder_taken(t2, FIRST))
V.VIL4F_BF1_ON = True
tf2, stf2, ownf2, _x, _y, sf2 = world(src="FORT1")
sf2["hplan"] = {"plan": {"North gap": [FIRST]}}
check("a FORT1 plan is not VIL1's (own guard)", not V.holder_taken(tf2, FIRST))
tt, stt, ownt, fot, _l2, st_ = world()
V._holder_plan(tt, stt, st_, VM, ownt, fot)
tt.roles = {u["id"]: "line2" for u in ownt}
mem = R2._mem(tt)
fr = {v["id"] for v in R2._free(tt, stt, [], mem, set(), ("line2",), R2.FOOT_ROLES, 16)}
hold_ids = {x for v in st_["hplan"]["plan"].values() for x in v}
check("H4's relief pool holds no VIL1 gap holder", not (fr & hold_ids), (fr, hold_ids))
check("H4's relief pool keeps the units without a gap (the spare)", {u["id"] for u in ownt if V.holder_rank(tt, u) is not None}
      - hold_ids <= fr, (fr, hold_ids))
V.VIL4F_BF1_ON = False
fr2 = {v["id"] for v in R2._free(tt, stt, [], mem, set(), ("line2",), R2.FOOT_ROLES, 16)}
V.VIL4F_BF1_ON = True
check("H4's relief pool: switch off gives the old pool (the holders are back in it)", bool(fr2 - fr) and (fr2 - fr) <= hold_ids,
      (hold_ids, fr, fr2))

# 8. full step (KNOWN_FIXES guard): Tactician.step on the scene, VIL6 on and the control run with the switch off
def full_step(on):
    VT.VIL6_ON = on
    tf, stf, ownf, foesf, _lg, sf = world()
    c = VM.plaza
    tf.anchor, tf.face = (c[0], c[1]), (c[0], c[1] + 400)
    tf.plan = {"intent": "Default plan: hold.", "posture": "defend"}
    tf.roles = {u["id"]: "general" if u["id"] == "A1.1" else "missile" if V.holder_rank(tf, u) is None else "line1" for u in ownf}
    tf.phase, tf.phase_since, tf.step_since = "battle", 0, 0
    tf.gabil.avail, tf.gabil.known = {}, True
    for k in range(16, 24):
        tf.step(PF.mkst(ownf + foesf, k), {})
    VT.VIL6_ON = True
    cnt = {}
    for g in tf.last_groups or []:
        n = g.get("name", "")
        if n.startswith("VIL1 hold ") and " fight" not in n:
            k = n[len("VIL1 hold "):].rsplit(" ", 1)[0]
            cnt[k] = cnt.get(k, 0) + 1
    return cnt


on_cnt, off_cnt = full_step(True), full_step(False)
check("full step, switch on: the hot gaps hold more units than the quiet ones, groups per gap " + str(on_cnt),
      sum(v for k, v in on_cnt.items() if k in HOT) > sum(v for k, v in on_cnt.items() if k not in HOT) and on_cnt.get("North gap", 0) >= 2,
      on_cnt)
check("full step, control (switch off): the old deal, the North gap has at most one holder (here VIL4e already falls back to the square) " + str(
    off_cnt), off_cnt.get("North gap", 0) <= 1 and off_cnt != on_cnt, off_cnt)

print("RESULT vil6: %s (%d errors)" % ("OK" if not fails else "FAIL", len(fails)))
sys.exit(len(fails))
