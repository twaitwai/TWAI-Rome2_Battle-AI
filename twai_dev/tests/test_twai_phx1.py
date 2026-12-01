"""test_twai_phx1.py - PHX1: pikes and hoplites as one phalanx block in the centre of line 1 (twai_pikewall.py, owner
rules 1 and 2, 21.11.): block place, advance to contact, CO1 anchor, phalanx on near the enemy (PH1 hook), exceptions.
Synthetic scenes in metres, the line faces +z from the anchor (0, 0), types from twai_units.json (Gre_Bronze_Shield_Pike
is a pike, AOR_9_lucanian_hoplites a hoplite: role pike_inf, twai_pikes.label "spear phalanx").
Start: python twai_dev\\tests\\test_twai_phx1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import twai_bracecharge as _BRP  # noqa: E402
_BRP.BR1_ON = _BRP.BR1B_ON = False   # pin 01.12. (BR1): check 2e asserts that a block member attacks its PR1 pair while E1.2 charges it; the owner rule BR1 makes it brace first
import os

import twai_exec as X
import twai_formation as CO
import twai_pairfront as PRF
import twai_phalanx as PH
import twai_pikewall as PKW
import twai_marchline as MLN
MLN.PKW2_ON = False   # PKW2 replaces PKW1's waits and walks the wall to its depth step by step (test_twai_pkw2.py); these checks pin PKW1's own wait and one-step depth rule
import twai_tactics as T
import twai_linefront as LF1M; LF1M.LF1_ON = False   # LF1 pinned off (owner 23.11. rule changes the checked line and post)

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


def tactician(logs, roles, st, phase="hold", posture="defend"):
    t = T.Tactician(DB, log=logs.append)
    t.phase, t.phase_since, t.plan, t.roles = phase, 0, {"intent": "x", "posture": posture}, dict(roles)
    t.anchor, t.face, t.front_ref = (0.0, 0.0), (0.0, 300.0), None
    t.init_men = {u["id"]: u["men"] for u in st["units"]}
    t.notes, t.tick = {}, st["tick"]
    return t


def gof(groups):
    return {u: g for g in groups for u in g["units"]}


def slots_of(groups, st):
    plan = {"intent": "t", "groups": [dict(g) for g in groups]}
    ex = X.Executor()
    ex.set_plan(plan, st)
    out = {}
    for g in ex.groups:
        out.update(g.get("slots") or {})
    return out


LINE = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1", "A1.6": "line1",
        "A1.7": "line1", "A1.8": "line1"}


def march_scene(tick=5, extra=()):
    """S H S P S H S from left to right (S sword, H hoplite, P pike); his army 700 m away."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -150, 0), unit("A1.3", HOP, -100, 0),
          unit("A1.4", SWORD, -50, 0), unit("A1.5", PIKE, 0, 0), unit("A1.6", SWORD, 50, 0), unit("A1.7", HOP, 100, 0),
          unit("A1.8", SWORD, 150, 0), unit("E1.1", SWORD, -60, 700), unit("E1.2", SWORD, 60, 700)] + list(extra)
    return scene(tick, us)


def order_of(sl, ids):
    return [u for _x, u in sorted((sl[u][0], u) for u in ids if u in sl)]


print("--- 1. pikes and hoplites side by side in the centre of line 1 (full Tactician.step)")
logs = []
st = march_scene()
t = tactician(logs, LINE, st)
t.step(st)
G = t.last_groups
wall = next((g for g in G if g["name"] == PKW.WALL), None)
check("1a: one 'Line 1 pike wall' group holds the pike A1.5 and both hoplites A1.3 and A1.7",
      wall is not None and set(wall["units"]) == {"A1.3", "A1.5", "A1.7"}, [(g["name"], g["units"]) for g in G])
sl = slots_of(G, st)
order = order_of(sl, ("A1.2", "A1.3", "A1.4", "A1.5", "A1.6", "A1.7", "A1.8"))
check("1b: the block is in the centre: two other units left, two right (S S H P H S S)",
      [order.index(u) for u in ("A1.3", "A1.5", "A1.7")] in ([2, 3, 4], [4, 3, 2]) and len(order) == 7, order)
check("1c: the pike in the middle of the block, the hoplites beside it", order.index("A1.5") == 3, order)
blk = sorted(("A1.3", "A1.5", "A1.7"), key=lambda u: sl.get(u, (0, 0))[0])
_wd = lambda u: __import__("twai_linekeep").width(st["by_id"][u])   # noqa: E731  (WS1: the DP1 order width)
gaps = [sl[b][0] - sl[a][0] - (_wd(a) + _wd(b)) / 2.0 for a, b in zip(blk, blk[1:])] if all(u in sl for u in blk) else [99]
check("1d: gaps between block neighbours at most 2 m, no overlap", all(-0.01 <= g <= PKW.PKW1_GAP_M + 0.01 for g in gaps),
      gaps)
check("1e: logged once 'PHX1: phalanx block A1.3, A1.5, A1.7 in the centre of line 1'",
      sum(1 for l in logs if l.startswith("PHX1: phalanx block A1.3, A1.5, A1.7 in the centre of line 1")) == 1,
      [l for l in logs if "PHX1" in l or "PKW1" in l])
logs = []
st = march_scene(extra=[unit("A1.9", HOP, 0, -130)])
t = tactician(logs, dict(LINE, **{"A1.9": "reserve"}), st)
t.step(st)
wall = next((g for g in t.last_groups if g["name"] == PKW.WALL), None)
check("1f: a reserve hoplite joins the block in line 1, logged 'PHX1: A1.9 back into the phalanx block'",
      wall is not None and "A1.9" in wall["units"] and any(l.startswith("PHX1: A1.9 back into the phalanx block")
                                                           for l in logs), (wall, [l for l in logs if "PHX1" in l]))

print("--- 2. in the battle phase the block advances to contact instead of standing on its slot")


def battle_scene(tick=50, extra=()):
    """The game test 20261121_202222: the block (hoplite A1.3, pike A1.5) in the centre, A1.2 fights 100 m to its left;
    no enemy in the block's own frontage."""
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, -22, 0), unit("A1.5", PIKE, 22, 0),
          unit("A1.2", SWORD, -120, 0), unit("E1.1", SWORD, -120, 60), unit("E1.2", SWORD, -80, 70)] + list(extra)
    return scene(tick, us)


def battle(extra=(), groups=None):
    st = battle_scene(extra=extra)
    logs = []
    t = tactician(logs, {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "line1"}, st, phase="engage",
                  posture="attack")
    gs = groups if groups is not None else [
        {"name": "Pair A1.2", "units": ["A1.2"], "task": "attack", "target": "E1.1", "run": True},
        {"name": "Line 1", "units": ["A1.3", "A1.5"], "task": "move", "to": [0, 0], "shape": "line", "face": [0, 300],
         "engage_within_m": 40.0}]
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return t, st, gs, logs


t, st, gs, logs = battle()
w = next((g for g in gs if g["name"] == PKW.WALL), {})
check("2a: enemy foot in front of the line 60 to 70 m ahead, none in the block's frontage: the block marches on to "
      "their depth (60 m, no 30 m limit), it does not stand on its slot",
      set(w.get("units", [])) == {"A1.3", "A1.5"} and w.get("task") == "move" and abs(w["to"][1] - 60.0) <= 5.0, w)
PKW.PHX1_ON = False
t, st, gs, logs = battle()
w = next((g for g in gs if g["name"] == PKW.WALL), None)
PKW.PHX1_ON = True
check("2b: switch off: the old pike wall (the pike alone) reforms on its wall line (z 0)",
      w is not None and w["units"] == ["A1.5"] and abs(w["to"][1]) <= 0.01, w)
t, st, gs, logs = battle(extra=[unit("E1.4", SWORD, -22, 35), unit("E1.5", SWORD, 22, 70)])
o = gof(gs)
check("2c: an enemy 35 m in front of the hoplite's slot: it attacks; the pike's enemy 70 m ahead: no attack yet, the "
      "pike marches straight ahead to it", o.get("A1.3", {}).get("task") == "attack"
      and o["A1.3"].get("target") == "E1.4" and o.get("A1.5", {}).get("task") == "move"
      and abs(o["A1.5"]["to"][1] - 35.0) <= 5.0, (o.get("A1.3"), o.get("A1.5")))

LINE4 = {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.5": "line1", "A1.6": "line1"}


def pr1_scene(tick, ez):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.2", SWORD, -110, 0), unit("A1.3", HOP, -22, 0),
          unit("A1.5", PIKE, 22, 0), unit("A1.6", SWORD, 110, 0)]
    us += [unit("E1.%d" % (k + 1), SWORD, x, ez[k]) for k, x in enumerate((-110, -22, 22, 110))]
    return scene(tick, us)


logs = []
st = pr1_scene(60, (90, 90, 90, 90))
t = tactician(logs, LINE4, st, phase="engage", posture="attack")
t.step(st)
o = gof(t.last_groups)
check("2d: with PR1 (90 m, before contact): nobody attacks, the block and the line advance straight ahead",
      all(o.get(u, {}).get("task") == "move" for u in ("A1.2", "A1.3", "A1.5", "A1.6"))
      and o.get("A1.5", {}).get("name") == PKW.WALL, {u: (o.get(u, {}).get("name"), o.get(u, {}).get("task"))
                                                      for u in ("A1.2", "A1.3", "A1.5", "A1.6")})
st = pr1_scene(61, (90, 24, 40, 90))
t.step(st)
o = gof(t.last_groups)
pr = PRF.contact_pairs(t) or {}
check("2e: contact (E1.2 24 m from the hoplite): each block member attacks its PR1 pair (A1.3 E1.2, A1.5 E1.3)",
      o.get("A1.3", {}).get("target") == "E1.2" == pr.get("A1.3") and o.get("A1.5", {}).get("target") == "E1.3"
      == pr.get("A1.5") and o["A1.5"].get("task") == "attack", (pr, o.get("A1.3"), o.get("A1.5")))

print("--- 3. CO1: the block is the anchor of the line")


def co_scene(tick=70):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, -22, 0), unit("A1.5", PIKE, 22, 0),
          unit("A1.4", SWORD, -80, 5), unit("A1.6", SWORD, 80, 20), unit("A1.2", SWORD, -150, -40),
          unit("E1.1", SWORD, 0, 600)]
    return scene(tick, us)


def co_run():
    st = co_scene()
    logs = []
    t = tactician(logs, {"A1.1": "general", "A1.2": "line1", "A1.3": "line1", "A1.4": "line1", "A1.5": "line1",
                         "A1.6": "line1"}, st, phase="advance", posture="attack")
    gs = [{"name": "Line 1", "units": ["A1.3", "A1.5", "A1.4", "A1.6"], "task": "move", "to": [0, 60], "shape": "line",
           "face": [0, 360], "run": False},
          {"name": "Line 1 LC1 A1.2", "units": ["A1.2"], "task": "move", "to": [-150, -40], "shape": "line",
           "face": [-150, 260], "run": False}]
    PKW.apply(t, st, gs, t.foes(st))
    CO.apply(t, st, gs, t.foes(st))
    return gof(gs), logs


o, logs = co_run()
check("3a: A1.4 5 m ahead of the block walks on (lead 12.5 m = 10 s at the hoplite's walk); A1.2 standing on its slot "
      "40 m behind does not hold the line", o.get("A1.4", {}).get("task") == "move", o.get("A1.4"))
check("3b: A1.6 20 m ahead of the block waits for it, logged 'CO1: A1.6 waits for the line'",
      o.get("A1.6", {}).get("name") == "Line 1 CO1 waits A1.6" and any(l.startswith("CO1: A1.6 waits for the line")
                                                                       for l in logs), (o.get("A1.6"), logs))
PKW.PHX1_ON = False
o, logs = co_run()
PKW.PHX1_ON = True
check("3c: switch off: the old reference (the rearmost line 1 unit, A1.2 on its slot) holds A1.4 too",
      o.get("A1.4", {}).get("name") == "Line 1 CO1 waits A1.4", o.get("A1.4"))

print("--- 4. phalanx on within 150 m, off for a march beyond (twai_phalanx hook, keys from the json)")


def ph_setup(ez, phase="engage"):
    us = [unit("A1.1", GEN, 0, -80, 100), unit("A1.3", HOP, -22, 0), unit("A1.5", PIKE, 22, 0),
          unit("E1.1", SWORD, 0, ez)]
    st = scene(80, us)
    logs = []
    t = tactician(logs, {"A1.1": "general", "A1.3": "line1", "A1.5": "line1"}, st, phase=phase, posture="attack")
    gs = [{"name": "Line 1", "units": ["A1.3", "A1.5"], "task": "move", "to": [0, 0], "shape": "line", "face": [0, 300]}]
    PRF.PR1_ON = False
    try:
        PKW.apply(t, st, gs, t.foes(st))
    finally:
        PRF.PR1_ON = True
    return t, st, logs


t, st, logs = ph_setup(120)
far = {"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [-22, 100], "shape": "line"}
w = PH.want(t, st["by_id"]["A1.3"], far, set(PH.phal_keys(DB, HOP)), t.foes(st), st)
check("4a: a block member 120 m from the enemy wishes the phalanx on even on a 100 m march", w[0] == "on"
      and "phalanx block" in w[1], w)
t, st, logs = ph_setup(400)
w_far = PH.want(t, st["by_id"]["A1.3"], far, set(PH.phal_keys(DB, HOP)), t.foes(st), st)
hold = {"name": "Line 1", "units": ["A1.3"], "task": "move", "to": [-22, 0], "shape": "line"}
w_hold = PH.want(t, st["by_id"]["A1.3"], hold, set(PH.phal_keys(DB, HOP)), t.foes(st), st)
check("4b: 400 m from the enemy: off for the march ('marches ...'), on while it holds",
      w_far[0] == "off" and w_far[1].startswith("marches") and w_hold[0] == "on", (w_far, w_hold))
t, st, logs = ph_setup(120)
out = []
for uid in ("A1.3", "A1.5"):
    u = st["by_id"][uid]
    PH.unit(t, u, far if uid == "A1.3" else dict(far, units=["A1.5"], to=[22, 100]),
            set(DB.get(u["type"]).get("active_abilities") or []), t.foes(st), st, out)
check("4c: PH1 switches both on through its own toggle logic, keys from the json: the pike phalanx (%s) and the "
      "hoplite phalanx (%s)" % (PH.phal_keys(DB, PIKE), PH.phal_keys(DB, HOP)),
      "o=A1.5,ability,%s" % PH.phal_keys(DB, PIKE)[0] in out and "o=A1.3,ability,%s" % PH.phal_keys(DB, HOP)[0] in out
      and PH.state(t).belief.get("A1.5") == "on", (out, [l for l in logs if "Phalanx" in l]))
PKW.PHX1_ON = False
t, st, logs = ph_setup(120)
w_off = PH.want(t, st["by_id"]["A1.3"], far, set(PH.phal_keys(DB, HOP)), t.foes(st), st)
PKW.PHX1_ON = True
check("4d: switch off: PH1's old rule (a 100 m march: phalanx off)", w_off[0] == "off", w_off)

print("--- 5. exceptions: melee, emergency; the GE4 escort joins")


def attack(uid, eid, name, **kw):
    g = {"name": name, "units": [uid], "task": "attack", "target": eid, "run": True, "on_target_lost": "nearest"}
    g.update(kw)
    return g


base = [attack("A1.2", "E1.1", "Pair A1.2"),
        {"name": "Line 1", "units": ["A1.5"], "task": "move", "to": [22, 0], "shape": "line", "face": [22, 300]}]
t, st, gs, logs = battle(extra=[unit("E1.9", SWORD, -22, 18)], groups=base + [attack("A1.3", "E1.9", "Pair A1.3")])
check("5a: a hoplite in melee stays in its fight", gof(gs).get("A1.3", {}).get("name") == "Pair A1.3", gof(gs).get("A1.3"))
t, st, gs, logs = battle(groups=base + [attack("A1.3", "E1.2", "Guard general GE1 A1.3")])
st["by_id"]["A1.1"].update(x=-22.0, z=10.0)
gs = base + [attack("A1.3", "E1.2", "Guard general GE1 A1.3")]
PRF.PR1_ON = False
PKW.apply(t, st, gs, t.foes(st))
PRF.PR1_ON = True
check("5b: a GE1 emergency with the general 10 m from the hoplite: it helps him",
      gof(gs).get("A1.3", {}).get("name") == "Guard general GE1 A1.3", gof(gs).get("A1.3"))
t, st, gs, logs = battle(groups=base + [attack("A1.3", "E1.2", "Guard general GE4 A1.3")])
check("5c: the general's GE4 escort hoplite joins the block, logged 'PHX1: A1.3 back into the phalanx block'",
      gof(gs).get("A1.3", {}).get("name", "").startswith(PKW.WALL)
      and any(l.startswith("PHX1: A1.3 back into the phalanx block (Guard general GE4") for l in logs),
      (gof(gs).get("A1.3"), logs))

print("--- 6. switch off, errors")
PKW.PHX1_ON = False
logs = []
st = march_scene()
t = tactician(logs, LINE, st)
t.step(st)
PKW.PHX1_ON = True
check("6a: switch off: no hoplite in the wall, the pike alone stays in Line 1 as before",
      not any(g["name"].startswith(PKW.WALL) for g in t.last_groups)
      and {"A1.3", "A1.5", "A1.7"} <= set(next(g for g in t.last_groups if g["name"] == "Line 1")["units"]),
      [(g["name"], g["units"]) for g in t.last_groups])
logs = []
t2 = tactician(logs, LINE, st, phase="engage")
bad = scene(50, [unit("A1.3", HOP, 0, 0)])
bad["units"][0]["x"] = None
try:
    PKW.apply(t2, bad, [{"name": None, "units": ["A1.3", "A1.9"]}], [])
    bad["units"][0]["z"] = None
    ok = PKW.phalanx_wish(t2, bad["units"][0], {}, [unit("E1.1", SWORD, 0, 50)], bad) is None
except Exception as e:  # noqa
    ok = False
check("6b: broken input never raises (logged as PKW1 error, no phalanx wish); switch on by default",
      ok and any(l.startswith("PKW1 error") for l in logs) and PKW.PHX1_ON is True, logs)

print("%d checks, %d failed" % (N[0], len(fails)))
raise SystemExit(len(fails))
