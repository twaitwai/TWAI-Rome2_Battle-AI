"""test_twai_bo1.py - BO1 (owner 22.11.): one fixed order of the pike and hoplite block for the battle, pikes in the
middle, hoplites left and right (twai_blockorder.py); PHX1 and PR1 use it, in contact a Claude or PT1 target beside a
member's slot is dropped. Game test 20261122_194728: three line orders per battle, the pike crossed behind A1.3 and
A1.6, Claude and PT1 pulled members onto side targets.
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json.
Start: python twai_dev\\tests\\test_twai_bo1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os

import twai_blockorder as BO
import twai_pairfront as PRF
import twai_pikewall as PKW
import twai_tactics as T
import twai_blockswap as BO2M; BO2M.BO2_ON = False   # BO2 pinned off (owner 23.11.: no swap within 250 m, a far swap goes behind the wall)

MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []
N = [0]
PIKE, HOP, SWORD, GEN = "Gre_Bronze_Shield_Pike", "AOR_9_lucanian_hoplites", "Gal_Shortswordsmen", "Rom_General"


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, typ, x, z, men=150, width=40.0):
    role = DB.role_of({"type": typ})
    kind = "cav" if T.is_cav(role) else "ranged" if T.is_missile(role) else "inf"
    return {"id": uid, "side": uid[0], "type": typ, "kind": kind, "x": float(x), "z": float(z),
            "bearing": 0.0 if uid[0] == "A" else 180.0, "men": men, "routing": False, "moving": False, "visible": True,
            "ammo": None, "general": uid == "A1.1", "width": width, "hidden": False, "under_fire": False, "range": None,
            "idle": False, "ctl": True, "spear": False, "alt": None, "ability": None}


def scene(tick, units):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "buildings": {}}


def tactician(logs, roles, st, phase="advance", posture="attack"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def late(t, st, groups, pr1=False):
    PRF.PR1_ON = pr1
    try:
        PKW.apply(t, st, groups, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return groups


ROLES = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.6": "line1", "A1.7": "line1"}


def deployed(tick, x3=-42.0, x6=0.0, x2=42.0, z=0.0, enemy=(), x7=84.0):
    """Deployment of battle 3: hoplites A1.3, A1.6, then the pike A1.2 at the right end, sword A1.7."""
    us = [unit("A1.1", GEN, 0, z - 80, 100), unit("A1.3", HOP, x3, z), unit("A1.6", HOP, x6, z),
          unit("A1.2", PIKE, x2, z), unit("A1.7", SWORD, x7, z)] + list(enemy)
    return scene(tick, us)


def foot(uid, x, z):
    return unit(uid, SWORD, x, z)


def line1(depth, us=("A1.3", "A1.6", "A1.2", "A1.7")):
    return [{"name": "Line 1", "units": list(us), "task": "move", "to": [0, depth], "shape": "line",
             "face": [0, depth + 300], "run": False}]


FAR = (foot("E1.1", -40, 600), foot("E1.2", 40, 600))

print("--- 1. the block order: pikes in the middle, decided once per battle")
logs = []
st = deployed(10, enemy=FAR)
t = tactician(logs, ROLES, st)
bo = BO.block_order(t, st)
check("1a: deployed A1.3, A1.6, A1.2 (pike at the right end): BO1 order A1.3, A1.2, A1.6", bo == ["A1.3", "A1.2", "A1.6"],
      bo)
check("1b: logged once 'BO1: block order A1.3, A1.2, A1.6 (pikes in the middle ...'",
      sum(1 for l in logs if l.startswith("BO1: block order A1.3, A1.2, A1.6")) == 1, logs)
st2 = deployed(30, x3=40.0, x6=-40.0, x2=0.0, enemy=FAR)
check("1c: kept for the battle: the units stand elsewhere later, the order stays",
      BO.block_order(t, st2) == ["A1.3", "A1.2", "A1.6"] and BO.block_order(t, st2, ["A1.6", "A1.3"]) == ["A1.3", "A1.6"],
      BO.block_order(t, st2))
t4 = tactician([], ROLES, st)
us4 = scene(10, [unit("A1.3", HOP, -90, 0), unit("A1.6", HOP, -45, 0), unit("A1.8", HOP, 90, 0),
                 unit("A1.2", PIKE, 0, 0), unit("A1.5", PIKE, 45, 0)] + list(FAR))
check("1d: two pikes, three hoplites (two stood left): A1.3, A1.6 | A1.2, A1.5 | A1.8",
      BO.block_order(t4, us4) == ["A1.3", "A1.6", "A1.2", "A1.5", "A1.8"], BO.block_order(t4, us4))

print("--- 2. PHX1 uses it")
blk = [st["by_id"][x] for x in ("A1.3", "A1.6", "A1.2")]
units = blk + [st["by_id"]["A1.7"]]
left, mid, right = PKW._centre(t, units, {"A1.3", "A1.6", "A1.2"}, ["A1.3", "A1.6", "A1.2", "A1.7"],
                               ["A1.3", "A1.2", "A1.6"])
check("2a: _centre with an old PR1 order A1.3, A1.6, A1.2 (pike at the end): the block in BO1 order",
      [u["id"] for u in mid] == ["A1.3", "A1.2", "A1.6"], [u["id"] for u in mid])
left0, mid0, right0 = PKW._centre(t, units, {"A1.3", "A1.6", "A1.2"}, ["A1.3", "A1.6", "A1.2", "A1.7"])
check("2b: without BO1 (old call): the pike stays at the end", [u["id"] for u in mid0] == ["A1.3", "A1.6", "A1.2"],
      [u["id"] for u in mid0])
logs = []
st = deployed(10, enemy=FAR)
t = tactician(logs, ROLES, st)
o = gof(late(t, st, line1(100)))
w = o.get("A1.2", {})
check("2c: the march: one wall group A1.3, A1.2, A1.6", w.get("name") == PKW.WALL
      and w.get("units") == ["A1.3", "A1.2", "A1.6"], w)

print("--- 3. PR1 freezes with the block contiguous in BO1 order")


def freeze_scene(on):
    BO.BO1_ON = on
    logs = []
    try:
        st = deployed(10, enemy=FAR)
        t = tactician(logs, ROLES, st)
        BO.block_order(t, st)   # the battle's order from the deployment
        late(t, st, line1(100))
        st = deployed(40, x3=-42.0, x6=-84.0, x2=0.0, x7=42.0, enemy=(foot("E1.1", -40, 95), foot("E1.2", 40, 95)))
        t.last_groups = []       # no executor slots: the lateral places where they stand (scrambled)
        m = PRF.update(t, st, t.foes(st))
    finally:
        BO.BO1_ON = True
    return m, logs, t


m, logs, t = freeze_scene(True)
check("3a: scrambled at 100 m (A1.6, A1.3, A1.2, A1.7 laterally): PR1 order A1.3, A1.2, A1.6, A1.7",
      m.get("order") == ["A1.3", "A1.2", "A1.6", "A1.7"], (m.get("order"), logs))
pl = [PRF._lat(m["place"][x], (0.0, 0.0), (1.0, 0.0)) for x in m["order"]]
check("3b: the fixed lateral places still run left to right in that order", pl == sorted(pl), pl)
check("3c: logged 'BO1: line order with the block in its order: A1.3, A1.2, A1.6, A1.7 (was A1.6, A1.3, A1.2, A1.7)'",
      any(l.startswith("BO1: line order with the block in its order: A1.3, A1.2, A1.6, A1.7 (was A1.6, A1.3, A1.2")
          for l in logs), logs)
check("3d: PR1's frozen order is the BO1 order for the block",
      [x for x in PRF.frozen_order(t) if x in ("A1.2", "A1.3", "A1.6")] == BO.block_order(t, deployed(40)))
m0, logs0, _t = freeze_scene(False)
check("3e: switch off: the old freeze from the places (A1.6, A1.3, A1.2, A1.7)",
      m0.get("order") == ["A1.6", "A1.3", "A1.2", "A1.7"], m0.get("order"))

# 3f: PT1's start pairs cross the block order: re-paired by front
logs = []
st = deployed(10, x3=-42.0, x6=42.0, x2=0.0, enemy=FAR)
t = tactician(logs, ROLES, st)
late(t, st, line1(100))
en = (foot("E1.3", -42, 95), foot("E1.4", 0, 95), foot("E1.7", 42, 95))
st = deployed(20, x3=-42.0, x6=42.0, x2=0.0, enemy=en)
t.assign = {"A1.3": ("E1.7", 15), "A1.2": ("E1.4", 15), "A1.6": ("E1.3", 15)}   # PT1 by the deployed order
mine = [st["by_id"][x] for x in ("A1.3", "A1.2", "A1.6", "A1.7")]
pairs = PRF.assign(t, st, mine, t.foes(st)) or {}
check("3f: PT1 pairs A1.3-E1.7 and A1.6-E1.3 cross the block order: re-paired by front (A1.3-E1.3, A1.2-E1.4, "
      "A1.6-E1.7)", pairs.get("A1.3") == "E1.3" and pairs.get("A1.2") == "E1.4" and pairs.get("A1.6") == "E1.7", pairs)

print("--- 4. in contact: a Claude or PT1 target beside the slot is dropped, a front target kept")


def contact(groups, phase="engage", melee=True):
    logs = []
    st = deployed(10, x3=-42.0, x6=42.0, x2=0.0, enemy=FAR)
    t = tactician(logs, ROLES, st, phase=phase)
    late(t, st, line1(0, ("A1.3", "A1.2", "A1.6", "A1.7")))
    en = [foot("E1.2", 0, 60), foot("E1.3", 42, 60), foot("E1.4", -140, 60)]
    if melee:
        en.append(foot("E1.1", -42, 20))   # A1.3 in melee
    st = deployed(11, x3=-42.0, x6=42.0, x2=0.0, enemy=en)
    t.directives = {g["units"][0]: ({"action": "attack", "target": g["target"]}, 70, 11)
                    for g in groups if g["name"].startswith("Claude:")}
    gs = line1(0, [x for x in ("A1.3", "A1.2", "A1.6", "A1.7") if x not in {u for g in groups for u in g["units"]}])
    gs += [dict(g) for g in groups]
    late(t, st, gs)
    return t, st, gof(gs), logs


def att(uid, eid, name):
    return {"name": "%s %s" % (name, uid), "units": [uid], "task": "attack", "target": eid, "run": True}


t, st, o, logs = contact([att("A1.6", "E1.4", "Claude:")])
check("4a: Claude directive of A1.6 on the side target E1.4: popped, A1.6 stays in the block",
      "A1.6" not in t.directives and o.get("A1.6", {}).get("name", "").startswith(PKW.WALL), (t.directives, o.get("A1.6")))
check("4b: logged 'BO1: A1.6 keeps its front: target E1.4 is not in front of its slot (... drops the Claude directive)'",
      any(l.startswith("BO1: A1.6 keeps its front: target E1.4 is not in front of its slot") and
          l.endswith("drops the Claude directive)") for l in logs), logs)
t, st, o, logs = contact([att("A1.6", "E1.4", "Plan:"), att("A1.2", "E1.2", "Plan:")])
check("4c: PT1 task of A1.6 on E1.4 dropped (into the block), PT1 task of A1.2 on E1.2 in front kept",
      o.get("A1.6", {}).get("name", "").startswith(PKW.WALL) and o.get("A1.2", {}).get("name") == "Plan: A1.2",
      (o.get("A1.6"), o.get("A1.2")))
foes = t.foes(st)
u6 = st["by_id"]["A1.6"]
sl = BO.slot_lat(t, st, "A1.6", t.__dict__.get("_pkw1"))
near = foot("E1.8", sl + 20 + 8, 60)
far_ = foot("E1.9", sl + 20 + 12, 60)
st["units"] += [near, far_]
st["by_id"].update({"E1.8": near, "E1.9": far_})
t.directives = {"A1.6": ({"action": "attack", "target": "E1.8"}, 70, 11)}
k8 = BO.drops(t, st, u6, att("A1.6", "E1.8", "Claude:"), foes)
k9 = BO.drops(t, st, u6, att("A1.6", "E1.9", "Claude:"), foes)
check("4d: a target 8 m beyond the slot frontage is kept (and its directive), 12 m is dropped (BO1_FRONT_M 10)",
      k8 is False and k9 is True, (sl, k8, k9))
t, st, o, logs = contact([att("A1.6", "E1.4", "Claude:")], phase="advance", melee=False)
check("4e: before contact (no melee, no PR1 contact): the side directive is not BO1's business",
      not any(l.startswith("BO1: A1.6 keeps its front") for l in logs), logs)

print("--- 5. a member dies or routs, a unit joins")
logs = []
st = scene(10, [unit("A1.3", HOP, -84, 0), unit("A1.6", HOP, -42, 0), unit("A1.2", PIKE, 0, 0),
                unit("A1.8", HOP, 42, 0)] + list(FAR))
t = tactician(logs, dict(ROLES, **{"A1.8": "line1"}), st, phase="engage")
first = BO.block_order(t, st)
st = scene(20, [unit("A1.3", HOP, -84, 0), unit("A1.6", HOP, -42, 0, men=0), unit("A1.2", PIKE, 0, 0),
                unit("A1.8", HOP, 42, 0)] + list(FAR))
late(t, st, [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.8"], "task": "move", "to": [0, 0], "shape": "line"}])
after = BO.block_order(t, st)
check("5a: A1.6 dies: the order closes up (A1.3, A1.2, A1.8), logged 'BO1: A1.6 gone: the block closes up'",
      first == ["A1.3", "A1.6", "A1.2", "A1.8"] and after == ["A1.3", "A1.2", "A1.8"]
      and any(l.startswith("BO1: A1.6 gone: the block closes up") for l in logs), (first, after, logs))
gs = [{"name": "Line 1", "units": ["A1.3", "A1.2", "A1.8"], "task": "move", "to": [0, 0], "shape": "line"}]
late(t, st, gs)
wall = [g for g in gs if g["name"] == PKW.WALL]
check("5b: the wall is one contiguous run A1.3, A1.2, A1.8 (2 m gaps)",
      len(wall) == 1 and wall[0]["units"] == ["A1.3", "A1.2", "A1.8"] and wall[0]["gap"] == PKW.PKW1_GAP_M,
      [(g["name"], g["units"]) for g in gs])
st["by_id"]["A1.8"]["routing"] = True
check("5c: a routing member stays in the order (it may rally), but is no wall member",
      BO.block_order(t, st) == ["A1.3", "A1.2", "A1.8"] and BO.block_order(t, st, ["A1.3", "A1.2"]) == ["A1.3", "A1.2"])
st["by_id"]["A1.8"]["routing"] = False
j = unit("A1.9", HOP, -150, 0)
st["units"].append(j)
st["by_id"]["A1.9"] = j
check("5d: a reserve hoplite that joins on the left goes to the outer left end",
      BO.block_order(t, st) == ["A1.9", "A1.3", "A1.2", "A1.8"] and any(l.startswith("BO1: A1.9 joins") for l in logs),
      BO.block_order(t, st))
st5 = scene(3, [unit("A1.3", HOP, 50, 0), unit("A1.2", PIKE, -50, 0)] + list(FAR))
check("5e: a new battle (the tick runs back) decides again: pike A1.2 left, hoplite A1.3 right of it",
      BO.block_order(t, st5) == ["A1.2", "A1.3"], BO.block_order(t, st5))

print("--- 6. switch off, errors")
BO.BO1_ON = False
logs = []
st = deployed(10, enemy=FAR)
t = tactician(logs, ROLES, st)
off = (BO.block_order(t, st), BO.freeze(t, st, ["A1.6", "A1.2"], {"A1.6": 0.0, "A1.2": 1.0}),
       BO.drops(t, st, st["by_id"]["A1.6"], att("A1.6", "E1.1", "Claude:"), t.foes(st)))
BO.BO1_ON = True
check("6a: switch off: no order, freeze unchanged, no drop", off[0] is None and off[1][0] == ["A1.6", "A1.2"]
      and off[2] is False, off)
logs = []
t = tactician(logs, ROLES, st)
bad = scene(10, [{"id": "A1.3", "side": "A", "type": HOP, "kind": "inf", "x": None, "z": None, "men": 100}])
try:
    r = (BO.block_order(t, bad), BO.freeze(t, bad, ["A1.3", "A1.7"], {}),
         BO.drops(t, bad, bad["units"][0], {"name": "Claude: A1.3", "target": "E1.1"}, []))
    ok = r[1][0] == ["A1.3", "A1.7"] and r[2] is False
except Exception as e:  # noqa
    ok, r = False, e
check("6b: broken input never raises (old order kept); switch on by default, BO1_FRONT_M 10",
      ok and BO.BO1_ON is True and BO.BO1_FRONT_M == 10.0, (r, logs))

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
