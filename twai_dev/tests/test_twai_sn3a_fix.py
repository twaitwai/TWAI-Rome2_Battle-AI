"""test_twai_sn3a_fix.py - SN3a fix 07.12. (critic round 1, extra point; battle A of game test 20261207_011840,
walled city Brundisium, the AI defends): street cavalry A1.2 sent 54 order changes, ARB0b "move (110, 215), move
(95, 35), ..." 4 to 5 times in 10 s while the trace said "Street cav: lurks at knot 40, next route in 2 s".
Cause: a lurking rider (SN5a twai_cavdefence.lurk) is held only while m["bad"] > now; on the retry tick
twai_streetcav._step found no route, set m["bad"] = now + SC_REPLAN_S and gave no group, so that one tick the old order
(the siege reserve "Cavalry wait at the square") went out; the next tick the lurk hold came back. Every 5 s two changes.
Fix: on a no-route tick the rider keeps its lurk hold (switch SC_LURK_KEEP_ON).
Scene: the SN5a scene B (Brundisium, A1.2 lurks at knot 23 after SN4 dropped its way), the route planner forced to
"no route". Start: python twai_dev\\tests\\test_twai_sn3a_fix.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

import twai_cavdefence as CD
import twai_paths as P
import twai_stadt as S
import twai_streetcav as SC
import twai_tactics as T

GAME = P.game_dir()
KARTEN = P.data_path(GAME, "twai_karten")
DB = T.UnitDB(os.path.join(os.path.dirname(os.path.abspath(P.__file__)), "twai_units.json"))
city = S.CityModel(KARTEN, "settlement_greek_ports/greek_port_a", "small")
CAPS = {"shot", "zone", "fire", "skirmish", "guard", "planner", "withdraw"}
CAV, PRI, BOW = "AOR_9_Campanian_Cav", "Rom_Principes_Early_Allied", "GAR_Gre_Local_Archers"
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, typ, x, z, men=150, kind="inf", b=0.0):
    return {"id": uid, "side": uid[0], "kind": kind, "type": typ, "x": float(x), "z": float(z), "men": men,
            "routing": False, "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False,
            "ammo": None, "range": 0, "width": 20.0, "idle": False, "alt": 2.3, "bearing": b, "general": uid == "A1.1"}


def mkst(units, tick):
    st = {"tick": tick, "phase": "battle", "units": [dict(u) for u in units], "buildings": {}, "vehicles": {},
          "caps": set(CAPS)}
    st["by_id"] = {u["id"]: u for u in st["units"]}
    return st


GEN = un("A1.1", "Gre_Royal_Cav", 139, 36, 39, kind="cav")
E17 = un("E1.7", PRI, 124, 30, 143, b=0.0)
A116 = un("A1.16", BOW, 126, 40, 41)
R = un("A1.2", CAV, 124, 91, 43, kind="cav")


def run(keep):
    """{tick: A1.2 group or None} from tick 134 to 175: A1.2 lurks at knot 23 (lurk_start at 133, retry at 153), every
    route search finds nothing."""
    SC.SC_LURK_KEEP_ON = keep
    log = []
    td = T.Tactician(DB, log=log.append)
    td.battle = {"kind": "siege", "ai": "defender", "text": "BATTLE TYPE SIEGE"}
    td.city, td.city_ok, td.place_fn = city, True, city.place_of
    U = [GEN, dict(R, x=135.0, z=110.0), A116, E17]
    td.step(mkst(U, 50), {})
    m = SC._mem(td)
    m["rec"].clear()
    m["rec"]["A1.2"] = {"ph": "ride", "tid": "E1.7", "pin": "A1.16", "knots": [(139.0, 118.0), (124.0, 91.0)], "k": 1,
                        "t": 133, "men0": 43, "cyc": 1, "hit": None, "start": (150.0, 96.0)}
    st = mkst(U, 133)
    CD.lurk_start(td, st, m, st["by_id"]["A1.2"], m["rec"]["A1.2"])
    o_pr, o_tg = SC.plan_route, CD.targets
    SC.plan_route = lambda tac, st_, u, e, p: (None, "no street behind %s" % e["id"])
    CD.targets = lambda tac, st_, own, tg: [(E17, A116)]
    out = {}
    try:
        for t in range(134, 176):
            gs = SC.groups(td, mkst(U, t), [E17], [], set())
            out[t] = next((g for g in gs if "A1.2" in g["units"]), None)
    finally:
        SC.plan_route, CD.targets = o_pr, o_tg
    return out, log, m


try:
    old, lg0, m0 = run(False)
    new, lg1, m1 = run(True)
    gaps0 = [t for t, g in old.items() if g is None]
    check("1 old code reproduces battle A: on the retry ticks (no route) A1.2 has no street cav group, so the old "
          "order goes out (every SC_REPLAN_S)", len(gaps0) >= 3 and 153 in gaps0, gaps0)
    check("2 fix: A1.2 has its lurk hold on every tick from 134 to 175", all(g is not None for g in new.values()),
          [t for t, g in new.items() if g is None])
    pts = {tuple(g.get("to") or ()) for g in new.values() if g}
    check("3 fix: always the same lurk point (one order, no flip)", len(pts) == 1, pts)
    check("4 the retry still runs every SC_REPLAN_S (m['bad'] moves on) and the no-route reason is logged once",
          m1["bad"]["A1.2"] >= 175 and len([x for x in lg1 if x.startswith("Street cav: A1.2 no route")]) == 1,
          (m1["bad"].get("A1.2"), [x for x in lg1 if "no route" in x]))
    check("5 no error line", not [x for x in lg0 + lg1 if "error" in x.lower()])
    check("6 switch default on", __import__("importlib").reload(SC).SC_LURK_KEEP_ON is True)
finally:
    SC.SC_LURK_KEEP_ON = True

if fails:
    print("RESULT sn3a_fix: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT sn3a_fix: OK (0 errors)")
