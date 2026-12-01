"""test_twai_fl1a.py - FL1a: executor gate of the owner rule R-FL1 (twai_flankrule.gate, hook in
twai_exec.Executor.attack_order): no walk round and no flank or rear run-up on a free enemy, phalanx movers never walk
round, cavalry waits facing free spears. Synthetic states (metres, bearing 0 = facing +z).
Start: python twai_dev\\tests\\test_twai_fl1a.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import copy

import twai_exec as X
import twai_flankrule as FL

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def unit(uid, kind, x, z, bearing=0.0, spear=False, routing=False, men=120):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z),
            "bearing": bearing, "men": men, "routing": routing, "moving": False, "visible": True, "ammo": None,
            "general": False, "width": 40.0, "hidden": False, "under_fire": False, "range": None, "idle": False,
            "ctl": True, "spear": spear}


FIELD = {"pa1_field": True, "phase": "battle"}


def scene(tick, us, extra=None):
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}}
    st.update(FIELD if extra is None else extra)
    return st


def att(uid, tgt, how=None, name=None, **kw):
    g = {"name": name or "D " + uid, "units": [uid], "task": "attack", "target": tgt, "run": True, "cycle": False}
    if how:
        g["attack_from"] = how
    g.update(kw)
    return g


def order(groups, units, extra=None, on=True, ticks=1):
    """Orders of the last of `ticks` executor ticks, with FL1 on or off."""
    FL.FL1_ON = on
    try:
        us = copy.deepcopy(units)
        ex = X.Executor()
        ex.set_plan({"intent": "t", "groups": copy.deepcopy(groups)}, scene(1, us, extra))
        o = None
        for k in range(1, ticks + 1):
            o = ex.step(scene(k, us, extra))
        return o, ex
    finally:
        FL.FL1_ON = True


check("switch FL1_ON is True by default", FL.FL1_ON is True)

# ---- bound()
E = unit("E1.4", "inf", 0, 0)
st = scene(1, [unit("A1.5", "inf", 0, 120), E])
check("bound: free enemy is not bound", not FL.bound(st, E, "A1.5"))
st = scene(1, [unit("A1.5", "inf", 0, 20), E])
check("bound: contact with the mover itself does not count", not FL.bound(st, E, "A1.5"))
st = scene(1, [unit("A1.5", "inf", 0, 120), unit("A1.2", "inf", 0, 25), E])
check("bound: another own unit in melee binds it", FL.bound(st, E, "A1.5"))
check("bound: a routing own unit does not bind",
      not FL.bound(scene(1, [unit("A1.5", "inf", 0, 120), unit("A1.2", "inf", 0, 25, routing=True), E]), E, "A1.5"))
check("bound: a routing enemy is never bound",
      not FL.bound(scene(1, [unit("A1.2", "inf", 0, 25), unit("E1.4", "inf", 0, 0, routing=True)]),
                   unit("E1.4", "inf", 0, 0, routing=True), "A1.5"))
st = scene(1, [unit("A1.5", "inf", 0, 120), unit("A1.6", "inf", 0, 30), E])
check("bound: a mate riding in beside (30 m) does not bind", not FL.bound(st, E, "A1.5", {"A1.6"}))
check("bound: the same unit not a mate binds at 30 m", FL.bound(st, E, "A1.5"))
st = scene(1, [unit("A1.5", "inf", 0, 120), unit("A1.2", "inf", 0, 60), E])
st["pk1_pinned"] = {"E1.4": "A1.2"}
check("bound: a PK2 pin by another unit counts", FL.bound(st, E, "A1.5"))
st["pk1_pinned"] = {"E1.4": "A1.5"}
check("bound: a PK2 pin by the mover itself does not count", not FL.bound(st, E, "A1.5"))

# ---- executor paths
FOOT = [unit("A1.5", "inf", 0, 120), unit("E1.4", "inf", 0, 0)]
o, ex = order([att("A1.5", "E1.4", "flank")], FOOT)
o0, _ = order([att("A1.5", "E1.4", "flank")], FOOT, on=False)
check("foot, attack_from flank, free target: attacks straight", o["A1.5"][0] == "attack", o)
check("foot, same scene, switch off: old flank run-up (move)", o0["A1.5"][0] == "move", o0)
check("log line 'FL1: A1.5 frontal on E1.4 (not bound)'", "FL1: A1.5 frontal on E1.4 (not bound)" in FL._LINES,
      FL._LINES)
del FL._LINES[:]
order([att("A1.5", "E1.4", "flank")], FOOT, ticks=5)
check("log at most every 10 s per unit", FL._LINES.count("FL1: A1.5 frontal on E1.4 (not bound)") == 1, FL._LINES)
del FL._LINES[:]

BOUND = FOOT + [unit("A1.2", "inf", 0, 24)]
o, _ = order([att("A1.5", "E1.4", "flank")], BOUND)
o0, _ = order([att("A1.5", "E1.4", "flank")], BOUND, on=False)
check("foot, attack_from flank, bound target: old flank run-up, as switch off", o["A1.5"] == o0["A1.5"]
      and o["A1.5"][0] == "move", (o["A1.5"], o0["A1.5"]))

BSIDE = FOOT + [unit("A1.2", "inf", 24, 0)]   # the binder at the side, not on the straight way
o, _ = order([att("A1.5", "E1.4", "flank")], BSIDE, extra=dict(FIELD, fl1_phal={"A1.5"}))
o0, _ = order([att("A1.5", "E1.4", "flank")], BSIDE, extra=dict(FIELD, fl1_phal={"A1.5"}), on=False)
check("... switch off: the phalanx mover walks to the flank point", o0["A1.5"][0] == "move", o0)
check("phalanx mover, bound target, attack_from: attacks straight (never walks round)", o["A1.5"][0] == "attack", o)

PIKE = [unit("A1.5", "inf", 0, 120), unit("E1.2", "inf", 0, 0, spear=True)]
FRX = dict(FIELD, fr1_blocks={"E1.2": "pike"})
o, _ = order([att("A1.5", "E1.2", "rear")], PIKE, extra=FRX)
o0, _ = order([att("A1.5", "E1.2", "rear")], PIKE, extra=FRX, on=False)
check("FR1: free pike block, foot rear attack: no walk round (attack)", o["A1.5"][0] == "attack", o)
check("FR1: switch off: the old FR1 walk round (move)", o0["A1.5"][0] == "move", o0)

SPEARS = [unit("A1.7", "cav", 0, 150), unit("E1.3", "inf", 0, 0, spear=True)]
o, _ = order([att("A1.7", "E1.3")], SPEARS)
check("cavalry vs free spears: halts facing them", o["A1.7"][0] in ("halt", "move") and
      abs(o["A1.7"][1]) < 1e-6 and abs(o["A1.7"][2] - 150) < 1e-6, o)
check("status and log say it waits", ex is not None and "FL1: A1.7 waits facing E1.3 (free spears)" in FL._LINES,
      FL._LINES)
o, _ = order([att("A1.7", "E1.3")], [unit("A1.7", "cav", 0, 20), unit("E1.3", "inf", 0, 0, spear=True)])
check("cavalry in contact with free spears: fights on (attack)", o["A1.7"][0] == "attack", o)
SIDE = [unit("A1.7", "cav", 150, 0), unit("E1.3", "inf", 0, 0, spear=True)]
o, _ = order([att("A1.7", "E1.3")], SIDE)
o0, _ = order([att("A1.7", "E1.3")], SIDE, on=False)
check("cavalry at the side of free spears: waits, no SP2 ride round", o["A1.7"][1:3] == (150.0, 0.0), o)
check("... switch off: the old SP2 ride round (move elsewhere)", o0["A1.7"][0] == "move" and o0["A1.7"][1:3] != (150.0, 0.0), o0)
SPB = SIDE + [unit("A1.2", "inf", 0, 24)]
o, _ = order([att("A1.7", "E1.3", "flank")], SPB)
o0, _ = order([att("A1.7", "E1.3", "flank")], SPB, on=False)
check("cavalry vs bound spears, attack_from flank: as switch off", o["A1.7"] == o0["A1.7"], (o, o0))

CAVF = [unit("A1.7", "cav", 0, 150), unit("E1.4", "inf", 0, 0)]
o, _ = order([att("A1.7", "E1.4", "rear")], CAVF)
check("cavalry vs free sword foot, attack_from rear: frontal charge", o["A1.7"][0] == "attack", o)

o, _ = order([att("A1.7", "E1.3", "rear", keep_range_m=120)], SPEARS)
o0, _ = order([att("A1.7", "E1.3", "rear", keep_range_m=120)], SPEARS, on=False)
check("missile cavalry with keep_range: unchanged", o["A1.7"] == o0["A1.7"], (o, o0))

o, _ = order([att("A1.7", "E1.3", "rear", name="Guard general A1.7")], SPEARS)
o0, _ = order([att("A1.7", "E1.3", "rear", name="Guard general A1.7")], SPEARS, on=False)
check("Guard general group: unchanged", o["A1.7"] == o0["A1.7"], (o, o0))

ROUT = [unit("A1.7", "cav", 0, 150), unit("E1.3", "inf", 0, 0, spear=True, routing=True)]
o, _ = order([att("A1.7", "E1.3", "rear", pursue=True)], ROUT)
o0, _ = order([att("A1.7", "E1.3", "rear", pursue=True)], ROUT, on=False)
check("routing target: unchanged", o["A1.7"] == o0["A1.7"], (o, o0))

SIEGE = {"phase": "battle"}
same = True
for gs, us in (([att("A1.5", "E1.4", "flank")], FOOT), ([att("A1.7", "E1.3")], SPEARS), ([att("A1.7", "E1.3")], SIDE)):
    a, _ = order(gs, us, extra=SIEGE, ticks=3)
    b, _ = order(gs, us, extra=SIEGE, ticks=3, on=False)
    same = same and a == b
check("siege / street (no pa1_field): orders identical on and off", same)

o, ex = order([att("A1.5", "E1.4", "flank")], FOOT, on=False, ticks=4)
check("switch off: no FL1 status", not any("FL1" in v for v in ex.status.values()), ex.status)
del FL._LINES[:]
order([att("A1.5", "E1.4", "flank")], FOOT, on=False, ticks=4)
check("switch off: nothing logged", not FL._LINES, FL._LINES)

print("RESULT: %d checks failed" % len(fails) if fails else "RESULT: OK (all checks passed)")
raise SystemExit(len(fails))
