"""test_twai_vil4c.py - VIL4c: VIL1 keeps its groups and claims on a tick where no enemy is visible but his units are
known (VIS1 ghosts at their last seen spot); attack and fight targets stay visible-only (game test 20261207_011840
battle B: a hidden tick built no VIL1 group and released every claim, the units changed owner and looked every which
way). Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_vil4c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_arbclaim as AC
import twai_enemyview as VI
import twai_paths as P
import twai_tactics as T
import twai_village as V

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE = "Gre_Bronze_Shield_Pike"
FOOT = ["A1.%d" % i for i in range(2, 8)]
TYPES = {"A1.1": ("Rom_General", "cav")}
TYPES.update({u: (PIKE, "inf") for u in FOOT})
for _i in range(1, 9):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied", "inf")


def unit(uid, x, z, vis=True):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 200 if uid[0] == "E" else 150, "routing": False, "moving": False, "visible": vis, "ammo": None,
            "general": uid == "A1.1", "width": None, "hidden": not vis, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos, hidden=()):
    us = [unit(k, x, z, k not in hidden) for k, (x, z) in pos.items()]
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
ATT = dict({"A1.1": (0, -560)}, **{u: (-75 + 30 * i, -420) for i, u in enumerate(FOOT)})
HIN = {"E1.%d" % i: (-45 + 10 * i, 60 + 10 * (i % 3)) for i in range(1, 9)}    # defenders inside, north half
ALL_E = tuple(HIN)


def tactician(logs, ai="attacker", kind="siege"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -420.0 if ai == "attacker" else 0.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack" if ai == "attacker" else "defend"}
    t.roles = {"A1.1": "general"}
    t.roles.update({u: "line1" for u in FOOT})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": ai, "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if kind:
        V.state(t)["model"] = VM
    return t


def vil(t, end=None):
    return [g for g in t.last_groups if g["name"].startswith("VIL1 ") and (end is None or g["name"].endswith(end))]


def owners(t):
    return {u: (AC.claim_of(t, u) or {}).get("src") for u in FOOT}


def attack_run(on, tick2=11):
    V.VIL4C_ON = on
    lg = []
    t = tactician(lg)
    t.step(scene(10, dict(ATT, **HIN)))
    a = {g["units"][0] for g in vil(t, "stage")}
    o1 = owners(t)
    st2 = scene(tick2, dict(ATT, **HIN), hidden=ALL_E)
    t.step(st2)
    t.st2 = st2
    return t, lg, a, o1


try:
    # ---------------------------------------------------------------- 1. attack: a hidden tick keeps the groups
    t, lg, a, o1 = attack_run(True)
    check("tick 10, defenders seen: six foot stage, VIL1 claims", a == set(FOOT)
          and all(v == "VIL1" for v in o1.values()), (a, o1))
    kn = VI.known(t, t.st2)
    check("tick 11, every defender hidden: none visible, all known as ghosts at their last seen spot",
          not t.foes(t.st2) and sorted(e["id"] for e in kn) == sorted(ALL_E) and all(VI.is_ghost(e) for e in kn),
          [(e["id"], e.get("ghost")) for e in kn])
    check("tick 11 hidden: the VIL1 stage groups stay for all six foot", {g["units"][0] for g in vil(t, "stage")}
          == set(FOOT), [g["name"] for g in t.last_groups])
    check("tick 11 hidden: no VIL1 claim released", all(v == "VIL1" for v in owners(t).values()), owners(t))
    check("tick 11 hidden: logged once 'VIL4c: no enemy in sight'",
          sum(1 for x in lg if x.startswith("VIL4c: no enemy in sight")) == 1, [x for x in lg if "VIL4c" in x])
    check("no VIL1 error", not any("VIL1 error" in x for x in lg), [x for x in lg if "error" in x])

    # ---------------------------------------------------------------- 2. control: the bug with the switch off
    t0, lg0, a0, o0 = attack_run(False)
    check("switch off: the hidden tick builds no VIL1 group (the game test bug)", a0 == set(FOOT) and not vil(t0),
          [g["name"] for g in vil(t0)])
    check("switch off: every VIL1 claim released on the hidden tick", all(v != "VIL1" for v in owners(t0).values()),
          owners(t0))
    check("switch off: no VIL4c line", not any("VIL4c" in x for x in lg0))

    # ---------------------------------------------------------------- 3. targets stay visible-only
    V.VIL4C_ON = True
    lg = []
    t = tactician(lg)
    t.step(scene(10, dict(ATT, **HIN)))
    V.state(t)["go"] = True
    gp = {g["name"]: g for g in VM.gaps}
    n = sorted({" ".join(g["name"].split()[1:3]) for g in vil(t, "stage")})[0]
    for u in FOOT:
        V.state(t)["through"][u] = True
    near = dict(HIN, **{u: (-45 + 20 * k, -20) for k, u in enumerate(FOOT)}, **{"A1.1": ATT["A1.1"]})
    t.step(scene(12, near, hidden=ALL_E))
    nm = [g["name"] for g in vil(t)]
    check("through, ghosts within 150 m but none visible: no attack on a ghost, to the centre instead",
          vil(t, "to the centre") and not vil(t, "attack") and not vil(t, "fight"), nm)
    check("no VIL1 group ever targets a hidden unit", not any(g.get("target") in ALL_E for g in vil(t)), nm)
    vis1 = ("E1.4",)
    t.step(scene(13, near, hidden=tuple(e for e in ALL_E if e not in vis1)))
    tg = {g.get("target") for g in vil(t) if g.get("task") == "attack"}
    check("one defender visible again: attacks go to it only", tg and tg <= set(vis1), (tg, [g["name"] for g in vil(t)]))

    # ---------------------------------------------------------------- 4. never seen: no groups
    lg = []
    t = tactician(lg)
    t.step(scene(10, dict(ATT, **HIN), hidden=ALL_E))
    check("enemies never seen: not known, VIL1 builds no group and claims nothing",
          not vil(t) and all(v != "VIL1" for v in owners(t).values()) and not any("VIL4c" in x for x in lg),
          [g["name"] for g in vil(t)])

    # ---------------------------------------------------------------- 5. defence: holders stay on a hidden tick
    def defence(on):
        V.VIL4C_ON = on
        lgd = []
        td = tactician(lgd, ai="defender")
        own = dict({"A1.1": (0, 0)}, **{u: (-50 + 20 * k, -10) for k, u in enumerate(FOOT)})
        out = {"E1.%d" % i: (-160 + 40 * i, 330) for i in range(1, 9)}
        td.step(scene(10, dict(own, **out)))
        h1 = {g["units"][0] for g in vil(td) if " hold " in g["name"]}
        td.step(scene(11, dict(own, **out), hidden=ALL_E))
        h2 = {g["units"][0] for g in vil(td) if " hold " in g["name"]}
        return h1, h2, lgd
    h1, h2, lgd = defence(True)
    check("defence: the gap holders keep their hold groups on a hidden tick", h1 and h1 == h2, (h1, h2))
    h1o, h2o, _l = defence(False)
    check("defence, switch off: the hold groups vanish on the hidden tick (old behaviour)", h1o and not h2o, (h1o, h2o))

    # ---------------------------------------------------------------- 6. direct call without a step: cache via tac
    V.VIL4C_ON = True
    lg = []
    t = tactician(lg)
    t.step(scene(10, dict(ATT, **HIN)))
    st = scene(11, dict(ATT, **HIN), hidden=ALL_E)
    check("without tac and without a step the view of the hidden tick is empty (why _his gets tac)", not V._his(st))
    out = V.groups(t, st, [], set())
    check("groups() called without Tactician.step: _his(st, tac) updates the VIS1 view, the ghosts count",
          {g["units"][0] for g in out if g["name"].endswith("stage")} == set(FOOT) and st.get("vis1"),
          [g["name"] for g in out])

    # ---------------------------------------------------------------- 7. field battle and full step guard
    def field(on):
        V.VIL4C_ON = on
        lgx = []
        tx = tactician(lgx, kind=None)
        tx.step(scene(10, dict(ATT, **{k: (x, z - 100) for k, (x, z) in HIN.items()})))
        tx.step(scene(11, dict(ATT, **{k: (x, z - 100) for k, (x, z) in HIN.items()}), hidden=ALL_E))
        return json.dumps(sorted(tx.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)
    check("field battle: the switch changes nothing", field(True) == field(False))
    errs = []
    for on in (True, False):
        V.VIL4C_ON = on
        lgy = []
        ty = tactician(lgy)
        for tk in range(10, 40, 3):
            ty.step(scene(tk, dict(ATT, **HIN), hidden=ALL_E if tk % 2 else ()))
        errs += [x for x in lgy if "error" in x.lower()]
    check("full Tactician.step, hidden and seen ticks, switch on and off: no error line", not errs, errs[:3])
    check("switch default on", __import__("importlib").reload(V).VIL4C_ON is True)
finally:
    V.VIL4C_ON = True

if fails:
    print("RESULT vil4c: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4c: OK (0 errors)")
