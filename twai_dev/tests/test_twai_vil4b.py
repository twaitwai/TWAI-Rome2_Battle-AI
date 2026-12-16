"""test_twai_vil4b.py - VIL4b: the missiles of a village attack follow the lead foot of their gap and shoot the nearest
visible enemy within 0.95 x their own range; MS1 and ML1 skip every "VIL1 missiles" group (game test 20261207_011840
battle B: A1.13 stood 65 m outside the main gap, ML1 clamped it to the field line, it kept 792 arrows all battle and
A1.4 waited behind it in the street). Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_vil4b.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_exec as X
import twai_mcover as MC
import twai_paths as P
import twai_tactics as T
import twai_village as V
V.VIL4D_UNITS_ON = False   # VIL4d fix pin 09.12.: this test measures the missiles behind the old quality move (all foot through)

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
# VIL4d no longer pinned off (fix 07.12., critic M3): 1500 vs 2400 men is quality through one gap by VIL4d too
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE = "Gre_Bronze_Shield_Pike"
FOOT = ["A1.%d" % i for i in range(2, 12)]            # ten foot units on one gap (quality)
ARCH = "A1.12"                                        # 3c_Aux_Archers, range 152 m
TYPES = {"A1.1": ("Rom_General", "cav"), ARCH: ("3c_Aux_Archers", "ranged")}
TYPES.update({u: (PIKE, "inf") for u in FOOT})
for _i in range(1, 13):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied", "inf")


def unit(uid, x, z, men=150, vis=True):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": vis, "ammo": 200 if uid == ARCH else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, hidden=()):
    us = [unit(k, x, z, 200 if k[0] == "E" else 150, k not in hidden) for k, (x, z) in pos.items()]
    return {"tick": tick, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}


def square(c, r):
    return [(c[0] - r, c[1] - r), (c[0] + r, c[1] - r), (c[0] + r, c[1] + r), (c[0] - r, c[1] + r)]


def fake_model(gaps, centre=(0.0, 0.0), zone_r=220.0):
    m = V.VillageModel.__new__(V.VillageModel)
    m.tile, m.size, m.houses, m.plaza, m.plaza_r = "settlement_test/test_minor_city_a", "minor_a", [], centre, 20
    m.nodes, m.streets, m.links, m.entries = {}, [], [], []
    for i, (x, z, w) in enumerate(gaps):
        inner = (centre[0] + (x - centre[0]) * 0.6, centre[1] + (z - centre[1]) * 0.6)
        m.nodes[100 + i] = {"id": 100 + i, "kind": "entry", "c": (x, z), "poly": []}
        m.nodes[200 + i] = {"id": 200 + i, "kind": "area", "c": inner, "poly": []}
        m.entries.append(100 + i)
        m.streets.append({"a": 100 + i, "b": 200 + i, "width": w, "len": V._d((x, z), inner)})
    m.zones = {0: [square((0, 0), 950), square(centre, zone_r)], 1: [square(centre, zone_r)]}
    m.finish()
    return m


VM = fake_model([(0, 150, 20), (150, 0, 20), (0, -150, 20), (-150, 0, 20)])
OWN = dict({"A1.1": (0, -560), ARCH: (60, -470)}, **{u: (-135 + 30 * i, -420) for i, u in enumerate(FOOT)})
HIS = {"E1.%d" % i: (-55 + 10 * i, 60 + 10 * (i % 3)) for i in range(1, 13)}   # all in the north half, inside


def tactician(logs, kind="siege"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -420.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", ARCH: "missile"}
    t.roles.update({u: "line1" for u in FOOT})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": "attacker", "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if kind:
        V.state(t)["model"] = VM
    return t


def grp(t, uid):
    return next((g for g in t.last_groups if uid in g["units"]), None)


def executor(t, st):
    gs, _w = X.normalize_plan({"groups": json.loads(json.dumps(t.last_groups))}, st)
    for g in gs:
        if g["task"] == "move":
            g["slots"] = X.compute_slots(g, st)
    return gs, X.resolve_overlaps(gs, st)


def at(pos, **kw):
    d = dict(pos)
    d.update(kw)
    return d


try:
    # ---------------------------------------------------------------- 1. before the go: behind the stage column
    V.VIL4B_ON = True
    import twai_vilfill as _VF   # VIL4b fix 15.12.: the missile wait (own test test_twai_vil4b_wait_1512.py) is off in this section
    _VF.VIL4B_WAIT_ON = False    # (the old rule: the missile goes to the stage column at once)
    lg = []
    t = tactician(lg)
    st = scene(10, at(OWN, **HIS))
    t.step(st)
    s = V.state(t)
    gname = s["aplan"]["gaps"][0]
    gp = {g["name"]: g for g in VM.gaps}[gname]
    ga = grp(t, ARCH)
    nfoot = len(s["aplan"]["want"][gname])
    behind = V._d(gp["pt"], ga["to"]) if ga else -1
    check("before the go: the missiles stand behind the stage column of their gap (a free single point)",
          ga and ga["name"] == "VIL1 missiles " + ARCH and ga["task"] == "move" and ga.get("shape") == "free"
          and abs(behind - (V.VIL1_STAGE_M + nfoot * V.VIL1_STAGE_STEP_M)) < 1.0, (ga, behind))
    gs0, notes = executor(t, st)
    check("resolve_overlaps never shifts the missile point", not [n for n in notes if ARCH in n], notes[:3])
    check("MS1/ML1 left the VIL1 missile group alone (no 'Missiles covered' group)",
          not any(g["name"].startswith("Missiles covered") for g in t.last_groups), [g["name"] for g in t.last_groups])

    _VF.VIL4B_WAIT_ON = True
    # ---------------------------------------------------------------- 2. the go, through, follow the lead
    stage = {g["units"][0]: tuple(g["to"]) for g in t.last_groups if g["name"].endswith(" stage")}
    t.step(scene(12, at(at(OWN, **HIS), **stage)))
    t.step(scene(14, at(at(OWN, **HIS), **{u: (gp["pt"][0] + (k % 2) * 4.0, gp["pt"][1]) for k, u in enumerate(FOOT)})))
    lead_p = (gp["pt"][0], gp["pt"][1] + 90.0 * (1 if gp["pt"][1] < 0 else -1))   # 90 m in, towards the centre
    ins = {u: (lead_p[0] + 6 * k, lead_p[1] - (10 * k if gp["pt"][1] < 0 else -10 * k)) for k, u in enumerate(FOOT)}
    arch_p = (gp["pt"][0], gp["pt"][1] - 120.0 * (1 if gp["pt"][1] < 0 else -1))    # outside, 120 m beyond the gap
    pos = at(at(at(OWN, **HIS), **ins), **{ARCH: arch_p})
    st2 = scene(16, pos)
    near = min(V._d(arch_p, p) for k, p in HIS.items())
    t.step(st2)
    ga = grp(t, ARCH)
    lead = min(ins.values(), key=lambda p: V._d(p, VM.plaza))
    check("after the go, no enemy in range (%d m > 0.95 x 152): the missiles move after the lead foot" % near,
          s["go"] and ga and ga["task"] == "move" and ga["name"] == "VIL1 missiles " + ARCH and near > 152 * 0.95,
          (ga, near))
    check("the follow point lies 40 m behind the lead, inside the street towards the gap",
          ga and abs(V._d(ga["to"], lead) - V.VIL4B_BACK_M) < 1.0 and V._d(ga["to"], gp["pt"]) < V._d(lead, gp["pt"]),
          (ga and ga["to"], lead))
    check("the follow point is a free single point (never shifted)", ga and ga.get("shape") == "free"
          and ga["positions"][0]["unit"] == ARCH)

    # ---------------------------------------------------------------- 3. in range: shoot from where it stands
    e1 = min(HIS, key=lambda k: V._d(HIS[k], lead))
    arch_in = (HIS[e1][0], HIS[e1][1] - 130.0 * (1 if gp["pt"][1] < 0 else -1))
    t.step(scene(18, at(pos, **{ARCH: arch_in})))
    ga = grp(t, ARCH)
    tgt = ga and ga.get("target")
    best = min(HIS, key=lambda k: V._d(HIS[k], arch_in))
    check("an enemy within 0.95 x its own range: the missiles shoot the nearest (keep range 0.8)",
          ga and ga["task"] == "attack" and tgt == best and abs(ga.get("keep_range_m", 0) - 152 * 0.8) < 1.0, ga)
    check("the shot is logged once with distance and range", any(x.startswith("VIL4b: %s shoots %s" % (ARCH, best))
                                                                 for x in lg), [x for x in lg if "VIL4b" in x])
    # hysteresis: the old target 148 m away (over 0.95 x range, under the range) is kept although another is nearer
    his2 = dict(HIS)
    tp = (arch_in[0], arch_in[1] + 148.0 * (1 if gp["pt"][1] < 0 else -1))
    other = "E1.12" if best != "E1.12" else "E1.11"
    his2 = dict(HIS)   # all inside, several nearer than the old target
    his2[best] = tp
    his2[other] = (arch_in[0] + 145.0, arch_in[1])
    inside = sum(1 for p in his2.values() if VM.is_inside(*p))
    t.step(scene(20, at(at(at(OWN, **ins), **his2), **{ARCH: arch_in})))
    ga = grp(t, ARCH)
    check("hysteresis: the target of the last tick (148 m) is kept while within the full range, nearer ones are "
          "not taken (%d of 12 of his units inside, VIL1 leads)" % inside,
          ga and ga["name"] == "VIL1 missiles %s shoot" % ARCH and ga.get("target") == best and not V.state(t)["open"],
          (ga, V.state(t)["open"]))
    # a hidden enemy in range is never a target (visible only)
    sgn = 1 if gp["pt"][1] < 0 else -1
    arch_h = (gp["pt"][0], gp["pt"][1] + 50.0 * sgn)                  # 50 m inside, the others over 150 m away
    hid = {best: (arch_h[0], arch_h[1] + 60.0 * sgn)}
    t.step(scene(22, at(at(at(OWN, **ins), **at(HIS, **hid)), **{ARCH: arch_h}), hidden=(best,)))
    ga = grp(t, ARCH)
    vis_near = min(V._d(arch_h, p) for k, p in HIS.items() if k != best)
    check("a hidden enemy 60 m away is no target (visible only, the next %d m): the missiles follow the foot" % vis_near,
          ga and ga["task"] == "move" and ga["name"] == "VIL1 missiles " + ARCH and vis_near > 152 * 0.95, ga)

    # ---------------------------------------------------------------- 4. MS1 / ML1 skip the VIL1 missile group
    check("MS1 skip: 'VIL1 missiles A1.12' and a defence 'VIL1 missiles North gap A1.8' are VIL1's",
          MC._vil4b_keeps({"name": "VIL1 missiles A1.12"}) and MC._vil4b_keeps({"name": "VIL1 missiles North gap A1.8"}))
    MC.FORT1F_MS1_ON = False   # FORT1f keeps FORT1 missiles (test_twai_fort1f); this check pins the VIL4b rule alone
    check("MS1 skip: FORT1 missiles, MS1's own and other groups are not skipped",
          not MC._vil4b_keeps({"name": "FORT1 missiles A1.8"}) and not MC._vil4b_keeps({"name": "Missiles"})
          and not MC._vil4b_keeps({"name": "VIL1 reserve A1.7"}))
    MC.FORT1F_MS1_ON = True
    V.VIL4B_ON = False
    check("MS1 skip off with the switch", not MC._vil4b_keeps({"name": "VIL1 missiles A1.12"}))
    lg0 = []
    t0 = tactician(lg0)
    t0.step(scene(10, at(OWN, **HIS)))
    g0 = grp(t0, ARCH)
    check("switch off: the old spot 65 m outside the main gap, ML1 clamps it to the line (the game test bug)",
          g0 and g0["name"].startswith("Missiles covered") and any("ML1: %s firing place clamped" % ARCH in x for x in lg0),
          (g0, [x for x in lg0 if "ML1" in x]))
    V.VIL4B_ON = True
    lg1 = []
    t1 = tactician(lg1)
    t1.step(scene(10, at(OWN, **HIS)))
    check("switch on: no ML1 clamp of the village missiles",
          not any("ML1: %s" % ARCH in x for x in lg1) and grp(t1, ARCH)["name"] == "VIL1 missiles " + ARCH,
          [x for x in lg1 if "ML1" in x])

    # ---------------------------------------------------------------- 5. FORT1 unchanged, field unchanged, full step
    lgf = []
    tf = tactician(lgf)
    sf = dict(V.state(tf), src="FORT1", place="fort", said=set(), mine=set(), mine_now=set(), through={},
              aplan=None, amode=None)
    stf = scene(10, at(OWN, **HIS))
    outf = V._attack(tf, stf, sf, VM, [u for u in stf["units"] if u["side"] == "E"], set(), 10)
    gf = next((g for g in outf if ARCH in g["units"]), None)
    check("FORT1 (same _attack): its missiles keep the old spot (a line group 65 m outside the main gap)",
          gf and gf["name"] == "FORT1 missiles " + ARCH and gf.get("shape") == "line", gf)

    def field(on):
        V.VIL4B_ON = on
        lgx = []
        tx = tactician(lgx, kind=None)
        tx.step(scene(10, at(OWN, **{k: (x, z - 100) for k, (x, z) in HIS.items()})))
        return json.dumps(sorted(tx.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)
    check("field battle: the switch changes nothing", field(True) == field(False))
    errs = []
    for on in (True, False):
        for tk in range(10, 30, 4):
            V.VIL4B_ON = on
            lgy = []
            ty = tactician(lgy)
            ty.step(scene(tk, at(OWN, **HIS)))
            errs += [x for x in lgy if "error" in x.lower()]
    check("full Tactician.step, switch on and off: no error line", not errs, errs[:3])
    check("switch default on", __import__("importlib").reload(V).VIL4B_ON is True)
finally:
    V.VIL4B_ON = True

if fails:
    print("RESULT vil4b: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4b: OK (0 errors)")
