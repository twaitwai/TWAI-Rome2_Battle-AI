"""test_twai_lnd1g.py - LND1 fix 08.12. (5) (twai_landing.LND1_OWN_PLANNER_ON): a ship the landing probe did not land
goes to the game AI planner (o=ID,defend at its land point, the ship only, never a release), under the pull guard: the
commander passes the E503R drift resends (LND.drift_seen); LND1_PULL_N own land units drifting while a ship is with the
planner: the ship gets one move to its water point (the bridge's planner-out order), the land orders go out again, no
ship goes to the planner again in this battle. Owner 08.12.: the planner landed A1.21 in 20261207_221833, the army was
pulled to one spot in 20261208_111206. Scene: village roman_minor_port_b (as test_twai_lnd1f).
LND1-OLD 09.12. (owner): the old fallback switch was removed, see git history. Left here: the drift hand-over to the
guard (G16, G17), the stay at sea without the planner (G20, G21, G23), the bridge planner-out order (G22). Way C is
test_twai_lnd1j.py.
Start: python twai_dev\\tests\\test_twai_lnd1g.py"""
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


def vrun(ticks, hook, ships=("A1.20",), caps=None):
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


PS = LND.LND1_PROBE_S
try:
    # LND1-OLD 09.12.: old planner fallback removed (owner)

    print("--- the commander hook with the real executor")
    exd = X.Executor()
    tac = T.Tactician(PF.DB, log=[].append)
    LND.state(tac).update(plan_t0=10, plan_until=60)
    ids = ["A1.2", "A1.3", "A1.4"]
    for k in range(11, 31):
        un = [{"id": x, "side": "A", "kind": "inf", "x": (200.0 + 10.0 * k if k > 15 else 200.0), "z": 30.0 * i,
               "men": 80, "routing": False, "moving": True} for i, x in enumerate(ids)]
        st = {"tick": k, "units": un, "by_id": {u["id"]: u for u in un}}
        exd.drift_msgs = []
        exd.order_lines(st, {x: ("move", 0.0, 30.0 * i, "run", 0.0) for i, x in enumerate(ids)})
        if exd.drift_msgs:
            LND.drift_seen(tac, st, exd.drift_msgs)
    check("G16 three units walking off an unchanged move: the E503R drift resends reach drift_seen with their ids",
          sorted(LND.state(tac).get("drift") or {}) == ids, LND.state(tac).get("drift"))
    src = open(os.path.join(os.path.dirname(LND.__file__), "twai_general2.py"), encoding="utf-8").read()
    check("G17 twai_general2 passes the drift resends to the guard right after the E503R log",
          "LND.drift_seen(self.tac, st, self.ex.drift_msgs)" in src and "import twai_landing as LND" in src)

    # LND1-OLD 09.12.: old planner fallback removed (owner)

    print("--- switch off, no planner call")
    t, lg, out = vrun(PS + 20, at_off(3))
    check("G20 switch off: the ship stays at sea (one move to the water point, no defend, no release)",
          len(moves(out)) == 1 and not every(out, ",defend,") and not every(out, ",release")
          and t.ship_hand["A1.20"]["own"]["step"] == "sea", every(out, ","))
    t, lg, out = vrun(PS + 20, at_off(3), caps={"shot", "zone", "fire", "skirmish", "guard", "withdraw"})
    check("G21 the bridge has no planner call: the ship stays at sea",
          len(moves(out)) == 1 and not every(out, ",defend,") and t.ship_hand["A1.20"]["own"]["step"] == "sea",
          every(out, ","))
    X.E503R_DRIFT_ON = False
    try:
        t, lg, out = vrun(PS + 20, at_off(3))
    finally:
        X.E503R_DRIFT_ON = True
    check("G23 the E503R drift measure is off (no pull guard possible): the ship stays at sea, no planner",
          len(moves(out)) == 1 and not every(out, ",defend,") and t.ship_hand["A1.20"]["own"]["step"] == "sea",
          every(out, ","))

    # LND1-OLD 09.12.: old planner fallback removed (owner)
    lsrc = open(LND.__file__, encoding="utf-8").read()
    lua = open(os.path.join(os.path.dirname(LND.__file__), "twai_battle4f.lua"), encoding="utf-8").read()
    check("G22 the old fallback switch is gone (LND1-OLD 09.12.); the bridge drops a planner unit on a move (planner-out order)",
          "LND1_OWN_PLANNER_ON =" not in lsrc and "local PLANNER_OUT = {move = true" in lua
          and "if planners[id] and (PLANNER_OUT[cmd]" in lua)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %r" % (e,))

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
