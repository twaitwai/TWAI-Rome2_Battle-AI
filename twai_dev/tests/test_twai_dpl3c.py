"""test_twai_dpl3c.py - DPL3c: routes round deployables from the memory reader (twai_dplroute.py, hooks in
twai_patharound, twai_cavroute, twai_streetcav, twai_streets, twai_route, twai_general2). Synthetic field scenes for PA1,
the real Brundisium city model for the street part (as test_twai_sn4.py; skipped without twai_karten).
Start: python twai_dev\\tests\\test_twai_dpl3c.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import json
import math
import os
import sys
import tempfile

import twai_dplroute as DPC
import twai_exec as X
import twai_patharound as PA

fails, N = [], [0]
TMP = tempfile.mkdtemp(prefix="twai_dpl3c_")
FILE = os.path.join(TMP, DPC.FILE_NAME)
NOW = [1000000.0]
DPC.clock = lambda: NOW[0]


def check(name, ok, info=""):
    N[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def write(items, status="ok", age=1.0, path=FILE):
    """Writes the reader file (items: (kind, x, z[, hp[, gone]])) and lets the module look again."""
    its = [{"id": i + 1, "kind": it[0], "x": it[1], "z": it[2], "cos": 1.0, "sin": 0.0,
            "hp": it[3] if len(it) > 3 else 0.0, "flags": 0, "gone": it[4] if len(it) > 4 else False}
           for i, it in enumerate(items)]
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "t": NOW[0] - age, "status": status, "scan_s": 1.0, "items": its}, f)
    DPC.reset()


def use(path):
    DPC.FILE_OVERRIDE = path
    DPC.reset()


def unit(uid, kind, x, z, width=40.0):
    return {"id": uid, "side": uid[0], "type": "t_" + uid, "kind": kind, "x": float(x), "z": float(z), "bearing": 0.0,
            "men": 120, "routing": False, "moving": False, "visible": True, "ammo": None, "general": False,
            "width": width, "hidden": False, "under_fire": False, "range": None, "idle": False, "ctl": True,
            "spear": False}


def route(kind, tz=300.0, tick=1):
    """PA1 route of A1.2 (kind) at (0, 0) attacking E1.1 at (0, tz) in an open field."""
    us = [unit("A1.2", kind, 0, 0, 30.0 if kind == "cav" else 40.0), unit("E1.1", "inf", 0, tz)]
    st = {"tick": tick, "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {}, "pa1_field": True,
          "phase": "battle"}
    m = {"group": {"name": "G", "units": ["A1.2"], "task": "attack", "target": "E1.1"}}
    return PA.route(X.Executor(), us[0], m, (0.0, tz), "E1.1", st, [us[1]])


# ---------------------------------------------------------------- A. input
print("--- A. input file")
use(os.path.join(TMP, "missing", DPC.FILE_NAME))
check("missing file: no item", DPC.items() == [])
use(FILE)
write([("deployable_stakes", 0.0, 150.0), ("deployable_barricade", 50.0, 50.0, 4000.0),
       ("deployable_fireball", 9.0, 9.0), ("deployable_caltrop", 70.0, 70.0, 100.0, True)])
its = DPC.items()
check("fresh ok file: stakes (trap) and barricade, fireball and the gone caltrop left out",
      sorted(i["cls"] for i in its) == ["barricade", "trap"], its)
check("footprint from DPL2's cells: stakes radius %.0f m (3 cells), break time 4000 hp %.0f s" % (
    DPC.radius("deployable_stakes"), DPC.break_s("deployable_barricade", 4000.0)),
    abs(DPC.radius("deployable_stakes") - 1.5 * DPC.CELL_M - DPC.MARGIN_M) < 1e-6
    and abs(DPC.break_s("deployable_barricade", 4000.0) - 4 * DPC.BARR_BREAK_S_PER_1000HP) < 1e-6)
write([("deployable_stakes", 0.0, 150.0)], age=DPC.STALE_S + 5)
stale = DPC.items()
write([("deployable_stakes", 0.0, 150.0)], status="scanning")
scan = DPC.items()
write([("deployable_stakes", 0.0, 150.0)])
NOW[0] += DPC.STALE_S + 1
late = DPC.items()
NOW[0] -= DPC.STALE_S + 1
check("stale file (%.0f s old), status scanning, a file that stops being written: no item" % (DPC.STALE_S + 5),
      stale == [] and scan == [] and late == [], (stale, scan, late))
write([("deployable_barricade", 0.0, 0.0, 4000.0), ("deployable_stakes", 0.0, 150.0)])
check("fix 19.12.: an item at exactly (0, 0) (unplaced pool item) is ignored",
      [i["kind"] for i in DPC.items()] == ["deployable_stakes"], DPC.items())
# XDIR1: the reader writes into the --dir folder (the exchange folder when the game uses one); twai_general2 sets DIR
DPC.FILE_OVERRIDE, DPC.DIR = None, os.path.join(TMP, "exchange")
os.makedirs(DPC.DIR, exist_ok=True)
write([("deployable_stakes", 0.0, 150.0)], path=os.path.join(DPC.DIR, DPC.FILE_NAME))
check("exchange folder setup: the file is read from DIR (the state folder)",
      DPC.file_path() == os.path.join(DPC.DIR, DPC.FILE_NAME) and len(DPC.items()) == 1, DPC.file_path())
DPC.DIR = None
use(FILE)

# ---------------------------------------------------------------- B. field (PA1)
print("--- B. field detours (PA1)")
write([("deployable_stakes", 0.0, 150.0)])
r = route("cav")
check("rider: stakes on the way, a side point round them (%s)" % (r,), isinstance(r, tuple) and abs(r[0]) > 20.0, r)
check("foot: walks through traps as before (straight)", route("inf") is None, route("inf"))
DPC.DPL3C_ON = False
check("switch off: the rider rides straight (old behaviour)", route("cav") is None)
DPC.DPL3C_ON = True
write([("deployable_stakes", 0.0, 150.0)], age=DPC.STALE_S + 5)
r1 = route("cav")
write([("deployable_stakes", 0.0, 150.0, 0.0, True)])
check("stale input or gone stakes: the rider rides straight", r1 is None and route("cav") is None, (r1, route("cav")))
write([("deployable_barricade", 0.0, 150.0, 4000.0)])
r = route("inf")
check("foot: a barricade on the way is gone round (%s)" % (r,), isinstance(r, tuple) and abs(r[0]) > 20.0, r)
write([("deployable_stakes", 0.0, 92.0)])
r = route("cav", tz=100.0)
check("rider attacks a unit 8 m behind its stakes: still round them, never through (%s)" % (r,),
      isinstance(r, tuple), r)
write([("deployable_stakes", 0.0, 112.0)])
check("stakes behind the target: no detour", route("cav", tz=100.0) is None)
write([("deployable_stakes", -30.0, 150.0), ("deployable_stakes", 30.0, 150.0)])
fills = [i for i in DPC.items() if i.get("fill")]
r = route("cav")
check("fix 19.12.: two stakes 60 m apart form one chain (fillers between), the rider does not thread the gap (%s)" % (r,),
      fills and isinstance(r, tuple) and abs(r[0]) > 30.0, (len(fills), r))

# ---------------------------------------------------------------- B2. guard: A1.13 in the barricade (owner 19.12.)
print("--- B2. guard: game test 20261219_163739, A1.13 walked into barricade 3035")
BAR = (-167.8, 383.1)
write([("deployable_barricade", BAR[0], BAR[1], 4000.0)])
RB = DPC.radius("deployable_barricade")


def walk(start, slot, ticks=40, step=5.0):
    """A1.13 (foot, 25 m wide) walks PA.move orders to its slot; returns (closest distance to the barricade, end)."""
    u = unit("A1.13", "inf", start[0], start[1], 25.0)
    ex, best = X.Executor(), 1e9
    for t in range(1, ticks + 1):
        st = {"tick": t, "units": [u], "by_id": {"A1.13": u}, "buildings": {}, "pa1_field": True, "phase": "battle",
              "fort1": True}
        m = {"group": {"name": "line1", "units": ["A1.13"], "task": "move"}}
        o = PA.move(ex, u, m, slot, [], st, "walk")
        p = (o[1], o[2]) if o and o[0] in ("move", "halt") else slot
        d = math.hypot(p[0] - u["x"], p[1] - u["z"])
        if d > 0.5:
            u["x"] += (p[0] - u["x"]) / d * min(step, d)
            u["z"] += (p[1] - u["z"]) / d * min(step, d)
        best = min(best, math.hypot(u["x"] - BAR[0], u["z"] - BAR[1]))
    return best, (u["x"], u["z"])


near, end = walk((-211.0, 378.0), (-166.0, 382.0))
check("slot inside the barricade footprint: the slot moves out, A1.13 never comes nearer than %.0f m (closest %.1f m, "
      "ends at %.0f, %.0f)" % (RB, near, end[0], end[1]), near >= RB, (near, end))
near, end = walk((-211.0, 378.0), (-120.0, 390.0))
check("slot beyond the barricade: A1.13 walks round, never into the footprint (closest %.1f m, ends at %.0f, %.0f)" % (
    near, end[0], end[1]), near >= RB and math.hypot(end[0] + 120.0, end[1] - 390.0) < 30.0, (near, end))

# ---------------------------------------------------------------- C. street net (Brundisium, as test_twai_sn4)
print("--- C. street net")
import twai_paths as P  # noqa: E402
GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten") if GAME else None
UNITS = P.data_path(GAME, "twai_units.json") if GAME else None
if not UNITS or not os.path.exists(UNITS) or not os.path.isdir(KARTEN):
    print("SKIP  street part (no twai_units.json or no twai_karten)")
else:
    import twai_cavdefence as _CD
    _CD.CD_ON = False
    import twai_cavroute as CR
    import twai_route as RT
    import twai_stadt as S
    import twai_streetcav as SC
    import twai_streets as STR
    import twai_tactics as T
    DB = T.UnitDB(UNITS)
    city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
    CAV, SWO = "AOR_9_Campanian_Cav", "MERC_Ita_Mercenary_Swordsmen"
    SHORT, LONG = "n19-n20", "n35-n23-n40-n20"
    T20, A_LONG = (-71.0, 84.0), (-38.0, 150.0)
    E0 = next(e for e in STR.edges(city) if {e["a"], e["b"]} == {19, 20})
    MID = tuple(E0["line"][len(E0["line"]) // 2])

    def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
        return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
                "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
                "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": b,
                "general": uid == "A1.1"}

    def mkst(units, tick):
        st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
              "caps": {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}}
        st["by_id"] = {u["id"]: u for u in st["units"]}
        return st

    B_LONG = math.degrees(math.atan2(A_LONG[0] - T20[0], A_LONG[1] - T20[1]))
    UNITS_ = [un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav"), un("A1.2", CAV, 85, 37, 47, kind="cav"),
              un("E1.4", SWO, *T20, b=B_LONG)]

    def plan():
        td = T.Tactician(DB, log=lambda s: None)
        td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
        td.city, td.city_ok, td.place_fn = city, True, city.place_of
        td.step(mkst(UNITS_, 50), {})
        st = mkst(UNITS_, 60)
        return SC.plan_route(td, st, st["by_id"]["A1.2"], st["by_id"]["E1.4"])

    write([])
    rt, why = plan()
    check("precondition: no deployable, the shortest %s is ridden" % SHORT, rt is not None and rt["names"] == SHORT,
          (rt and rt["names"], why))
    write([("deployable_stakes", MID[0], MID[1])])
    rt, why = plan()
    check("stakes on %s: that street is never chosen, the longer %s is ridden" % (SHORT, LONG),
          rt is not None and rt["names"] == LONG, (rt and rt["names"], why))
    av, _ex = DPC.cav_net(city, set(), None)
    there, back = STR.path(city, {19: 0.0}, 20, av), STR.path(city, {20: 0.0}, 19, av)
    check("the trap street is closed in both directions (n19 -> n20 and n20 -> n19 go round)",
          E0["id"] in av and there is not None and back is not None
          and all(e["id"] != E0["id"] for e in there[1] + back[1]), (there and there[0], back and back[0]))
    check("replan: a running ride whose rest passes the stakes counts as forbidden",
          DPC.knots_trap([MID, T20], 0, (MID[0] + 60.0, MID[1])) is not None
          and DPC.knots_trap([A_LONG, T20], 0, (139.0, 36.0)) is None)
    fx0 = DPC.foot_extra(city, {})
    write([("deployable_barricade", MID[0], MID[1], 4000.0)])
    rt, why = plan()
    check("barricade 4000 hp on %s: the break time makes the longer %s better" % (SHORT, LONG),
          rt is not None and rt["names"] == LONG, (rt and rt["names"], why))
    fx = DPC.foot_extra(city, {})
    check("foot (def_way): a trap street costs nothing, a barricade street its break time in metres (%s)" % fx,
          fx0 == {} and
          abs(fx.get(E0["id"], 0.0) - DPC.break_s("deployable_barricade", 4000.0) * DPC.REF_FOOT_MS) < 1e-6, fx)
    write([("deployable_barricade", MID[0], MID[1], 100.0)])
    rt, why = plan()
    check("a weak barricade (100 hp, %.0f s): the shortest %s stays the better way" % (
        DPC.break_s("deployable_barricade", 100.0), SHORT), rt is not None and rt["names"] == SHORT,
        (rt and rt["names"], why))
    write([("deployable_stakes", MID[0], MID[1])])
    DPC.DPL3C_ON = False
    rt, why = plan()
    DPC.DPL3C_ON = True
    check("switch off: the shortest %s again, stakes or not" % SHORT, rt is not None and rt["names"] == SHORT,
          (rt and rt["names"], why))

DPC.FILE_OVERRIDE = None
DPC.reset()
print("RESULT dpl3c: %s (%d checks, %d failed)" % ("OK" if not fails else "FAILED", N[0], len(fails)))
sys.exit(len(fails))

# DPL5 (owner 21.12.): a trap seen placed stays for the whole battle, a barricade goes when gone
import json as _json
DPC.reset()
_f = lambda its, st="ok": _json.dumps({"v": 1, "t": 100.0, "status": st, "items": its})
_a = {"id": 1, "kind": "deployable_stakes", "x": 10, "z": 20, "hp": 1000, "gone": False}
_b = {"id": 2, "kind": "deployable_barricade", "x": 50, "z": 20, "hp": 1000, "gone": False}
DPC.parse(_f([_a, _b]))
_its, _ = DPC.parse(_f([dict(_a, gone=True)]))
check("DPL5: a seen trap stays when gone or dropped, a gone barricade goes",
      sorted(i["id"] for i in _its if not i.get("fill")) == ["dpl stakes 1"], _its)
DPC.reset()
