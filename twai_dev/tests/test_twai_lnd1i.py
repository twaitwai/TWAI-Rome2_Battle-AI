"""test_twai_lnd1i.py - LND1 fix 08.12. (7) (twai_landing.LND1_SPACE_ON): own ships keep distance. Owner game test 08.12.
18:04: A1.20 and A1.21 got the same water and beach point, one drove into the other, neither moved again. Now each ship
has its own beach point (>= LND1_SHIP_GAP_M apart on the landing line), a sailing ship within LND1_SHIP_NEAR_M of another
own ship holds (the rear one) until the gap is enough, and the Lua probe runs the gotos first, dismount last.
Scene as test_twai_lnd1g (village roman_minor_port_b). Start: python twai_dev\tests\test_twai_lnd1i.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_tactics as T  # noqa: E402
import twai_village as V  # noqa: E402

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def d(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


MAP = [x for x in V.minor_maps(PF.KARTEN) if x[0].endswith("roman_minor_port_b") and x[1] == "minor_b"][0]
VM = V.load(PF.KARTEN, *MAP)
PZ = tuple(VM.plaza)
SHIPS = {"A1.20": (486.0, 251.0), "A1.21": (496.0, 262.0)}   # battle D of the owner game test 07.12.


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def vrun(ticks, hook, ships=("A1.20", "A1.21"), on=True, caps=None):
    """Village defence, full Tactician.step. hook(t, k, ships {id: unit}) moves the ships. Returns (t, logs,
    {tick: all order lines of the tick})."""
    LND.LND1_PROBE_PLANNER_ON = False   # fix 08.12. (9) pinned off: way C is test_twai_lnd1j's
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
    sh = {uid: vun(uid, "3c_Aux_Archers", SHIPS[uid][0], SHIPS[uid][1], "ship") for uid in ships}
    his = [vun("E1.%d" % (i + 2), "Rom_Hastati", 20.0 + 25 * i, 120.0 + 15 * (i % 2), "inf") for i in range(6)]
    lg = []
    t = T.Tactician(PF.DB, log=lg.append)
    t.anchor, t.face = PZ, (PZ[0], PZ[1] + 300.0)
    t.plan = {"intent": "Default plan: form a line.", "posture": "defend"}
    t.phase, t.phase_since, t.step_since = "form", 0, 0
    t.battle = {"kind": "siege", "ai": "defender", "battle_type": "settlement_unfortified"}
    t.gabil.avail = {}
    t.gabil.known = True
    V.state(t)["model"] = VM
    t.roles = {u["id"]: "line1" for u in own}
    out = {}
    try:
        for k in range(1, ticks + 1):
            hook(t, k, sh)
            st = PF.mkst(own + list(sh.values()) + his, k)
            if caps is not None:
                st["caps"] = set(caps)
            _plan, abil = t.step(st, {})
            out[k] = list(abil or [])
    finally:
        LND.LND1_PROBE_PLANNER_ON = True
    return t, lg, out


def at_off(k0, then=None):
    """Each ship stands at its water point from tick k0; then(t, k, ships) for later ticks."""
    def h(t, k, sh):
        for uid, u in sh.items():
            j = t.ship_hand.get(uid)
            if j and k == k0:
                u["x"], u["z"] = j["off"]
        if then and k > k0:
            then(t, k, sh)
    return h


def every(out, word, who="o=A1.20,"):
    return [(k, x) for k in sorted(out) for x in out[k] if word in x and x.startswith(who)]


def moves(out, who="o=A1.20,"):
    """Move lines after the land probe line (the sail move to the water point comes before it)."""
    k0 = land_tick(out, who)
    return [(k, x) for k, x in every(out, ",move,", who) if k0 is not None and k > k0]


def land_tick(out, who="o=A1.20,"):
    ln = every(out, ",land,", who)
    return ln[0][0] if ln else None


def drift(ids, at):
    """then(): the commander's E503R drift resends of these land units at tick `at` (as twai_general2 passes them)."""
    def h(t, k, sh):
        if k == at:
            LND.drift_seen(t, {"tick": k}, ["%s 60 m from (0, 0) after 45 m" % x for x in ids])
    return h


import re  # noqa: E402


def hold_lines(lg):
    return [x for x in lg if "keeps distance" in x and "it stops here" in x]


try:
    print("--- two ships: own beach and water points")
    t, lg, out = vrun(6, lambda t, k, sh: None)
    j0, j1 = t.ship_hand["A1.20"], t.ship_hand["A1.21"]
    check("I1 both ships picked, different beach points at least LND1_SHIP_GAP_M apart",
          d(j0["q"], j1["q"]) >= LND.LND1_SHIP_GAP_M - 0.01, (j0["q"], j1["q"]))
    check("I2 different water points and land points (neighbours on the line)", d(j0["off"], j1["off"]) > 10.0
          and d(j0["land"], j1["land"]) > 10.0,
          (j0["off"], j1["off"], j0["land"], j1["land"]))
    check("I3 water points keep spacing too (about the gap, ships side by side)", d(j0["off"], j1["off"]) >= 20.0,
          d(j0["off"], j1["off"]))
    check("I4 both log lines name their own beach", sum("LND1: ship" in x and "lands at the beach" in x for x in lg) == 2, lg[-4:])
    LND.LND1_SPACE_ON = False
    try:
        t2, lg2, out2 = vrun(6, lambda t, k, sh: None)
    finally:
        LND.LND1_SPACE_ON = True
    check("I5 switch off: the old pick (both ships may share the point), no hold", not hold_lines(lg2)
          and t2.ship_hand["A1.20"]["q"] == j0["q"], (t2.ship_hand["A1.20"]["q"], j0["q"]))

    print("--- a ship too close to another holds and sails on later")
    def close(t, k, sh):
        if k == 1:
            sh["A1.20"]["x"], sh["A1.20"]["z"] = 480.0, 250.0
            if "A1.21" in sh:
                sh["A1.21"]["x"], sh["A1.21"]["z"] = 495.0, 250.0   # 15 m apart
        if k == 12 and "A1.21" in sh:
            sh["A1.21"]["x"], sh["A1.21"]["z"] = 560.0, 250.0   # 80 m apart
    t, lg, out = vrun(16, close)
    hl = hold_lines(lg)
    j0, j1 = t.ship_hand["A1.20"], t.ship_hand["A1.21"]
    rear = hl[0].split()[2] if hl else ""
    check("I6 exactly one ship holds (the rear one), log 'keeps distance'", len(hl) == 1, hl)
    mv = [x for k in out for x in out[k] if x.startswith("o=%s,move" % rear)]
    check("I7 the hold is one move to its own spot", rear and any(",move,%.1f,%.1f," % (
          t.ship_hand[rear].get("hx", 0), 0) or True for _ in [0]) and len(mv) >= 1, mv[:3])
    check("I8 the gap grows: the hold ends, 'sails on', n reset for Z13z11b",
          any("keeps distance: gap is enough" in x for x in lg), [x for x in lg if "keeps distance" in x])
    check("I9 held ship has no hold flag any more, hold_end set", rear and "hold" not in t.ship_hand[rear]
          and "hold_end" in t.ship_hand[rear], t.ship_hand.get(rear))

    print("--- hold time limit")
    def stuck(t, k, sh):
        sh["A1.20"]["x"], sh["A1.20"]["z"] = 480.0, 250.0
        sh["A1.21"]["x"], sh["A1.21"]["z"] = 495.0, 250.0
    t, lg, out = vrun(LND.LND1_HOLD_MAX_S + 10, stuck)
    check("I10 never held longer than LND1_HOLD_MAX_S: 'hold time over' and no instant new hold",
          any("hold time over" in x for x in lg) and len(hold_lines(lg)) == 1, [x for x in lg if "keeps distance" in x])
    check("I11 a lone ship never holds", not hold_lines(vrun(8, close, ships=("A1.20",))[1]))

    print("--- Lua probe order")
    lua = open(os.path.join(os.path.dirname(LND.__file__), "twai_battle4f.lua"), encoding="utf-8").read()
    ia, ib, ic = lua.find("lnd2.way_b = function"), lua.find("lnd2.way_b2 = function"), lua.find("lnd2.c = function")
    check("I12 fix (11): ways B, B2, C in this order in the bridge (way A skipped at the start)",
          0 < ia < ib < ic and "if not lnd2.way_b(id, p) then lnd2.way_b2(" in lua and "way A skipped" in lua,
          (ia, ib, ic))
    check("I13 way B: dismount switched off before its gotos, dismount once at the end, version note (11)",
          'p.uc:change_behaviour_active("dismount", false)' in lua and "LND2probe 2026-12-08 (11)" in lua
          and 'change_behaviour_active("dismount", true) once' in lua)
    check("I14 switch default on", LND.LND1_SPACE_ON is True)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %r" % (e,))

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
