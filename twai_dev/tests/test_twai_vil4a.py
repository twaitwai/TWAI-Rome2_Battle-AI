"""test_twai_vil4a.py - VIL4a: the village attack's stage, through and to-the-centre points are free single points, so
the executor's resolve_overlaps never shifts them and the "ready" go measures against the orders really sent (game
test 20261207_011840 battle B: stage points 15 m apart were shifted 25 to 200 m back, "all ready" never came, the
60 s timeout fired). Synthetic situations (positions in metres, types from twai_units.json).
Start: python twai_dev\\tests\\test_twai_vil4a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import os

import twai_exec as X
import twai_paths as P
import twai_tactics as T
import twai_village as V
V.VIL4D_UNITS_ON = False   # VIL4d fix pin 09.12.: this test measures the old quality move (all foot through one gap)
V.VIL4A_COL_ON = False   # VIL4a fix 09.12. pinned off: this test measures the shared inner point and the plaza
V.VIL4A_WP_ON = False   # round 2 H4 pinned off: this test measures the gap waypoint of every through group

MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))   # runtime code (twai_mod/code)
V.VIL4B_ON = False   # VIL4b pinned off: check 6 measures the old missile spot (a line group); test_twai_vil4b tests VIL4b
# VIL4d no longer pinned off (fix 07.12., critic M3): 1500 vs 2400 men is quality through one gap by VIL4d too
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


PIKE = "Gre_Bronze_Shield_Pike"
FOOT = ["A1.%d" % i for i in range(2, 12)]            # ten foot units on one gap (quality)
TYPES = {"A1.1": ("Rom_General", "cav"), "A1.12": ("3c_Aux_Archers", "ranged")}
TYPES.update({u: (PIKE, "inf") for u in FOOT})
for _i in range(1, 13):
    TYPES["E1.%d" % _i] = ("Rom_Principes_Early_Allied", "inf")


def unit(uid, x, z, men=150):
    t, kind = TYPES[uid]
    return {"id": uid, "side": uid[0], "type": t, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": men, "routing": False, "moving": False, "visible": True, "ammo": 20 if uid == "A1.12" else None,
            "general": uid == "A1.1", "width": None, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False}


def scene(tick, pos):
    us = [unit(k, x, z, 200 if k[0] == "E" else 150) for k, (x, z) in pos.items()]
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
OWN = dict({"A1.1": (0, -560), "A1.12": (60, -470)}, **{u: (-135 + 30 * i, -420) for i, u in enumerate(FOOT)})
HIS = {"E1.%d" % i: (-55 + 10 * i, 60 + 10 * (i % 3)) for i in range(1, 13)}   # all in the north half, inside


def tactician(logs, kind="siege"):
    t = T.Tactician(DB, log=logs.append)
    t.anchor, t.face = (0.0, -420.0), (0.0, 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "attack"}
    t.roles = {"A1.1": "general", "A1.12": "missile"}
    t.roles.update({u: "line1" for u in FOOT})
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": kind, "ai": "attacker", "battle_type": "settlement_unfortified"} if kind else None
    t.gabil.avail = {}
    t.gabil.known = True
    if kind:
        V.state(t)["model"] = VM
    return t


def vil(t, end=None):
    return [g for g in t.last_groups if g["name"].startswith("VIL1 ") and (end is None or g["name"].endswith(end))]


def executor(t, st):
    """The executor's path over the tactician's groups: normalize, slots, resolve_overlaps. -> (groups, notes)."""
    gs, _w = X.normalize_plan({"groups": json.loads(json.dumps(t.last_groups))}, st)
    for g in gs:
        if g["task"] == "move":
            g["slots"] = X.compute_slots(g, st)
    return gs, X.resolve_overlaps(gs, st)


def vnotes(notes):
    """Shift notes on VIL1's foot gap groups (stage, through, to the centre). The general's rear point may lie inside a
    long stage column and is still pushed back behind it (harmless: he waits further back)."""
    return [n for n in notes if n.startswith("VIL1 ") and n.split(":")[0].endswith(("stage", "through", "centre"))]


def run_stage(on):
    V.VIL4A_ON = on
    lg = []
    t = tactician(lg)
    st = scene(10, dict(OWN, **HIS))
    t.step(st)
    gs, notes = executor(t, st)
    return t, lg, st, gs, notes


V.VIL4G_FREE_ON = False   # VIL4g gives the general and riders free points too; this test pins VIL4a's scope (test_twai_vil4g)
try:
    # ---------------------------------------------------------------- 1. stage: one gap, ten foot, free points
    t, lg, st, gs, notes = run_stage(True)
    stg = vil(t, "stage")
    gaps = {" ".join(g["name"].split()[1:3]) for g in stg}
    check("quality attack: all ten foot stage at one gap", V.state(t)["amode"] == "quality" and len(stg) == 10
          and len(gaps) == 1, (V.state(t)["amode"], len(stg), gaps))
    check("every stage group is a free single point, its position is its 'to'",
          all(g["shape"] == "free" and len(g["positions"]) == 1 and g["positions"][0]["unit"] == g["units"][0]
              and abs(g["positions"][0]["x"] - g["to"][0]) < 0.01 and abs(g["positions"][0]["z"] - g["to"][1]) < 0.01
              for g in stg), [(g["name"], g.get("shape")) for g in stg])
    check("resolve_overlaps over the VIL1 foot stage groups: 0 shift notes", not vnotes(notes), vnotes(notes)[:3])
    sl = {u: p for g in gs for u, p in (g.get("slots") or {}).items()}
    check("the executor's slots are exactly the VIL1 stage points",
          all(X.dist(sl[g["units"][0]], g["to"]) < 0.01 for g in stg), [(g["units"][0], sl.get(g["units"][0])) for g in stg])
    check("no go yet (units far from their stage points), no VIL1 error",
          not V.state(t)["go"] and not any("VIL1 error" in x for x in lg), [x for x in lg if "VIL1" in x])
    sent = {g["units"][0]: tuple(sl[g["units"][0]]) for g in stg}
    other = [g for g in vil(t) if not g["name"].endswith(("stage", "through", "centre"))]
    check("other VIL1 groups (general, missiles) keep their shape", other and all(g.get("shape") != "free" for g in other)
          or not other, [(g["name"], g.get("shape")) for g in other])

    # ---------------------------------------------------------------- 2. the bug with the switch off
    t0, lg0, st0, gs0, notes0 = run_stage(False)
    stg0 = vil(t0, "stage")
    check("switch off: column stage points as before, resolve_overlaps shifts them (the game test bug)",
          all(g["shape"] == "column" for g in stg0) and len(vnotes(notes0)) >= 5, vnotes(notes0)[:3])
    check("switch off: same stage points and units as with the switch on (only the shape differs)",
          sorted((g["name"], tuple(g["to"])) for g in stg0) == sorted((g["name"], tuple(g["to"])) for g in stg))
    sl0 = {u: p for g in gs0 for u, p in (g.get("slots") or {}).items()}
    pos0 = dict(HIS, **{u: tuple(sl0[u]) for u in FOOT})
    pos0.update({u: OWN[u] for u in OWN if u not in FOOT})
    t0.step(scene(12, pos0))
    check("switch off: units on the shifted slots are never 'ready' (no go on all ready)",
          not any("all gap groups go at once (all ready)" in x for x in lg0), [x for x in lg0 if "go at once" in x])

    # ---------------------------------------------------------------- 3. ready go on the points sent, then through
    V.VIL4A_ON = True
    pos1 = dict(HIS, **sent)
    pos1.update({u: OWN[u] for u in OWN if u not in FOOT})
    st1 = scene(12, pos1)
    t.step(st1)
    check("switch on: units on the points sent: the go fires on 'all ready'", V.state(t)["go"] and any(
        x.startswith("VIL1: all gap groups go at once (all ready)") for x in lg), [x for x in lg if "go at once" in x])
    thr = vil(t, "through")
    check("after the go all ten go through as free single points", len(thr) == 10 and all(
        g["shape"] == "free" and len(g["positions"]) == 1 for g in thr), [(g["name"], g.get("shape")) for g in vil(t)])
    gp = {g["name"]: g for g in VM.gaps}[sorted(gaps)[0]]
    check("through: the gap point stays the waypoint, the point lies inside it (never behind the waypoint)",
          all(g["waypoints"] == [list(gp["pt"])] and X.dist(g["to"], VM.plaza) < X.dist(gp["pt"], VM.plaza)
              and abs(g["positions"][0]["x"] - g["to"][0]) < 0.01 for g in thr), [g.get("waypoints") for g in thr][:2])
    gs1, notes1 = executor(t, st1)
    check("through: 0 shift notes", not vnotes(notes1), vnotes(notes1)[:3])
    route_ok = all(X.dist(gp["pt"], [g for g in gs1 if g["name"] == n["name"]][0]["waypoints"][0]) < 0.01 for n in thr)
    check("through: the executor keeps the gap waypoint for the free point", route_ok)

    # ---------------------------------------------------------------- 4. to the centre
    pos2 = dict(HIS, **{u: (gp["pt"][0] + (k % 2) * 4.0, gp["pt"][1]) for k, u in enumerate(FOOT)})
    pos2.update({u: OWN[u] for u in OWN if u not in FOOT})
    t.step(scene(14, pos2))
    pos3 = dict(HIS, **{u: (-90 + 20 * k, -110) for k, u in enumerate(FOOT)})
    pos3.update({u: OWN[u] for u in OWN if u not in FOOT})
    st3 = scene(16, pos3)
    t.step(st3)
    ctr = vil(t, "to the centre")
    check("through the gap, no enemy within 150 m: to the centre as free single points on the plaza",
          len(ctr) == 10 and all(g["shape"] == "free" and X.dist(g["to"], VM.plaza) < 0.01 for g in ctr),
          [(g["name"], g.get("shape")) for g in vil(t)])
    gs3, notes3 = executor(t, st3)
    check("to the centre: 0 shift notes", not vnotes(notes3), vnotes(notes3)[:3])

    # ---------------------------------------------------------------- 5. full step guard, field battle unchanged
    def field(on):
        V.VIL4A_ON = on
        lgx = []
        tx = tactician(lgx, kind=None)
        tx.step(scene(10, dict(OWN, **{k: (x, z - 100) for k, (x, z) in HIS.items()})))
        return json.dumps(sorted(tx.last_groups, key=lambda g: g["name"]), sort_keys=True, default=str)
    check("field battle: the switch changes nothing", field(True) == field(False))
    errs = []
    for on in (True, False):
        for tk in range(10, 30, 4):
            V.VIL4A_ON = on
            lgy = []
            ty = tactician(lgy)
            ty.step(scene(tk, dict(OWN, **HIS)))
            errs += [x for x in lgy if "error" in x.lower()]
    check("full Tactician.step, switch on and off: no error line", not errs, errs[:3])
    check("switch default on", __import__("importlib").reload(V).VIL4A_ON is True)
finally:
    V.VIL4A_ON = True

if fails:
    print("RESULT vil4a: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT vil4a: OK (0 errors)")
