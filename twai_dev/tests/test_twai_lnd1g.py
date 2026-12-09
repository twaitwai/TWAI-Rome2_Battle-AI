"""test_twai_lnd1g.py - LND1 fix 08.12. (5) (twai_landing.LND1_OWN_PLANNER_ON): a ship the landing probe did not land
goes to the game AI planner (o=ID,defend at its land point, the ship only, never a release), under the pull guard: the
commander passes the E503R drift resends (LND.drift_seen); LND1_PULL_N own land units drifting while a ship is with the
planner: the ship gets one move to its water point (the bridge's planner-out order), the land orders go out again, no
ship goes to the planner again in this battle. Owner 08.12.: the planner landed A1.21 in 20261207_221833, the army was
pulled to one spot in 20261208_111206. Scene: village roman_minor_port_b (as test_twai_lnd1f).
Start: python twai_dev\\tests\\test_twai_lnd1g.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_exec as X  # noqa: E402
import twai_landing as LND  # noqa: E402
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


def vrun(ticks, hook, ships=("A1.20",), on=True, caps=None):
    """Village defence, full Tactician.step. hook(t, k, ships {id: unit}) moves the ships. Returns (t, logs,
    {tick: all order lines of the tick})."""
    LND.LND1_OWN_PLANNER_ON = on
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
        LND.LND1_OWN_PLANNER_ON = True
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
    print("--- probe end: the ship alone goes to the planner")
    t, lg, out = vrun(PS + 40, at_off(3))
    j = t.ship_hand["A1.20"]
    k0 = land_tick(out)
    df = every(out, ",defend,")
    f = df[0][1].split(",") if df else []
    check("G1 probe end (LND1_PROBE_S after the land line): one defend line for the ship at its land point, no sea move",
          k0 is not None and len(df) == 1 and df[0][0] - k0 == PS and len(f) == 5
          and d((float(f[2]), float(f[3])), j["land"]) < 0.1 and float(f[4]) == T.SHIP_DEFEND_R
          and not moves(out), (k0, df, moves(out)))
    check("G2 no defend line for any land unit, no release line at all",
          not [x for k in out for x in out[k] if ",defend," in x and not x.startswith("o=A1.20,")]
          and not [x for k in out for x in out[k] if ",release" in x], [x for k in out for x in out[k] if ",defend," in x])
    check("G3 the ship stays in stage self (Z13z11b's planner release, planner_check and watch never act), own step "
          "planner, hands_off", j["stage"] == "self" and j["own"]["step"] == "planner" and "A1.20" in t.hands_off,
          (j["stage"], j.get("own"), t.hands_off))
    check("G4 log LND1p: handed to the game AI planner, the ship only, no release",
          any("LND1p:" in x and "handed to the game AI planner" in x and "no release" in x for x in lg),
          [x for x in lg if "LND1" in x][-3:])
    check("G5 the hand-over asks the executor to resend all land orders next tick (E503R resend_at)",
          t.resend_at is not None and k0 is not None and t.resend_at == k0 + PS + 1, (t.resend_at, k0))

    print("--- the planner does not land it: no release from any path, back to sea after LND1_OWN_PLAN_MAX_S")
    t, lg, out = vrun(PS + LND.LND1_OWN_PLAN_MAX_S + 3 * T.SHIP_GAME_CHECK_S, at_off(3))
    j = t.ship_hand["A1.20"]
    k0 = land_tick(out)
    mv = moves(out)
    f2 = mv[0][1].split(",") if mv else []
    check("G6 a ship standing still with the planner gets no release line (Z13z11b 60 s, planner_check, take-back)",
          not [x for k in out for x in out[k] if ",release" in x] and not any("takes it back" in x for x in lg)
          and len(every(out, ",land,")) == 1, [x for k in out for x in out[k] if ",release" in x])
    check("G7 after LND1_OWN_PLAN_MAX_S one move to the water point (planner out), step sea, not hands_off, log",
          len(mv) == 1 and len(f2) == 7 and d((float(f2[2]), float(f2[3])), j["off"]) < 1.0
          and mv[0][0] - k0 == PS + LND.LND1_OWN_PLAN_MAX_S and j["own"]["step"] == "sea" and "A1.20" not in t.hands_off
          and any("LND1p:" in x and "did not land in" in x for x in lg), (mv, k0, j.get("own")))

    def away_then_in(t, k, sh):   # the planner first heads for (385, 256) far off the beach, later for the beach
        j = t.ship_hand.get("A1.20")
        if j and (j.get("own") or {}).get("step") == "planner":
            u, n = sh["A1.20"], k - j["own"]["t"]
            if n <= 25:
                u["x"], u["z"] = u["x"] - 4.0, u["z"] + 2.0
            else:
                u["x"], u["z"] = u["x"] + (j["q"][0] - u["x"]) * 0.05, u["z"] + (j["q"][1] - u["z"]) * 0.05
    t, lg, out = vrun(PS + 80, at_off(3, away_then_in))
    check("G8 the planner sails it away first: no take-back, no second land line, no move, no release",
          not any("takes it back" in x for x in lg) and len(every(out, ",land,")) == 1 and not moves(out)
          and not every(out, ",release") and t.ship_hand["A1.20"]["own"]["step"] == "planner",
          (moves(out), t.ship_hand["A1.20"].get("own")))

    def flip(t, k, sh):
        j = t.ship_hand.get("A1.20")
        if j and (j.get("own") or {}).get("step") == "planner" and k == j["own"]["t"] + 30:
            sh["A1.20"]["kind"] = "inf"
    t, lg, out = vrun(PS + 60, at_off(3, flip))
    check("G9 the troops land with the planner: stage done, not hands_off, they run to the army, no release",
          t.ship_hand["A1.20"]["stage"] == "done" and "A1.20" not in t.hands_off and "A1.20" in t.ship_join
          and any("troops of A1.20 are unloaded" in x for x in lg) and not every(out, ",release"),
          (t.ship_hand["A1.20"], t.hands_off))

    print("--- the pull guard")
    holder = {}

    def pull(n, ids=None):
        def h(t, k, sh):
            j = t.ship_hand.get("A1.20")
            if j and (j.get("own") or {}).get("step") == "planner" and k == j["own"]["t"] + 5 and "at" not in holder:
                holder["at"] = k
                LND.drift_seen(t, {"tick": k}, ["%s 60 m from (0, 0) after 45 m" % x
                                                for x in (ids or ["A1.%d" % (2 + i) for i in range(n)])])
        return h
    holder.clear()
    t, lg, out = vrun(PS + 60, at_off(3, pull(3)))
    j, s = t.ship_hand["A1.20"], LND.state(t)
    mv = moves(out)
    f3 = mv[0][1].split(",") if mv else []
    check("G10 3 drifting land units with the ship in the planner: at the guard's next step one move to the water "
          "point, step sea, not hands_off", len(mv) == 1 and mv[0][0] == holder.get("at", -9) and len(f3) == 7
          and d((float(f3[2]), float(f3[3])), j["off"]) < 1.0 and j["own"]["step"] == "sea" and "A1.20" not in t.hands_off,
          (mv, holder, j.get("own")))
    check("G11 log LND1p: army pulled ... ship back to TWAI, land orders again (resend_at), latched for the battle",
          any("LND1p: army pulled" in x and "A1.20 back to TWAI" in x for x in lg) and s.get("pulled") is True
          and t.resend_at == holder.get("at", -9) + 1, ([x for x in lg if "LND1p" in x], t.resend_at, holder))
    check("G12 after the pull no defend and no release line again, the ship stays at sea",
          len(every(out, ",defend,")) == 1 and not every(out, ",release") and j["own"]["step"] == "sea", every(out, ","))
    holder.clear()
    t, lg, out = vrun(PS + 30, at_off(3, pull(2)))
    check("G13 2 drifting land units (below LND1_PULL_N, guessed 3): nothing, the ship stays with the planner",
          LND.LND1_PULL_N == 3 and not moves(out) and t.ship_hand["A1.20"]["own"]["step"] == "planner"
          and not LND.state(t).get("pulled"), moves(out))
    holder.clear()
    t, lg, out = vrun(PS + 30, at_off(3, pull(0, ["A1.20", "A1.2", "A1.3"])))
    check("G14 the ship's own id is not counted (2 land units + the ship = no pull)",
          not moves(out) and not LND.state(t).get("pulled"), moves(out))
    t, lg, out = vrun(PS + 10, at_off(3, drift(["A1.2", "A1.3", "A1.4"], 40)))
    check("G15 drifts before the planner hand-over are not kept (the window starts at the hand-over)",
          not LND.state(t).get("drift") and not LND.state(t).get("pulled") and len(every(out, ",defend,")) == 1,
          LND.state(t).get("drift"))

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

    print("--- two ships")
    LND.LND1_SPACE_ON = False   # fix 08.12. (7): with spacing the two ships no longer get one land point
    try:
        t, lg, out = vrun(PS + 20, at_off(3), ships=("A1.20", "A1.21"))
    finally:
        LND.LND1_SPACE_ON = True
    d20, d21 = every(out, ",defend,"), every(out, ",defend,", "o=A1.21,")
    check("G18 two ships, the same land point: both go to the planner (one defend point)",
          len(d20) == 1 and len(d21) == 1 and t.ship_hand["A1.20"]["land"] == t.ship_hand["A1.21"]["land"]
          and not [x for k in out for x in out[k] if ",release" in x], (d20, d21))

    def other_beach(t, k, sh):
        j = t.ship_hand.get("A1.21")
        if j and j.get("own") and not j.get("moved_land"):
            j["moved_land"] = True
            j["land"] = (j["land"][0] + 100.0, j["land"][1])
        j0 = t.ship_hand.get("A1.20")
        if j0 and (j0.get("own") or {}).get("step") == "planner" and k == j0["own"]["t"] + 20:
            sh["A1.20"]["kind"] = "inf"   # the first ship's troops land
    t, lg, out = vrun(PS + 40, at_off(3, other_beach), ships=("A1.20", "A1.21"))
    d20, d21 = every(out, ",defend,"), every(out, ",defend,", "o=A1.21,")
    m21 = moves(out, "o=A1.21,")
    flip = t.ship_hand["A1.20"].get("t")
    check("G19 two ships, other land points: the second waits at sea (one move) and goes to the planner only after "
          "the first left it", len(d20) == 1 and len(d21) == 1 and m21 and m21[0][0] < d21[0][0]
          and d21[0][0] > d20[0][0] and t.ship_hand["A1.20"]["stage"] == "done" and d21[0][0] >= flip,
          (d20, d21, m21, flip))

    print("--- switch off, no planner call")
    t, lg, out = vrun(PS + 20, at_off(3), on=False)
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

    def flip_then_pull(t, k, sh):
        j = t.ship_hand.get("A1.20")
        o = (j or {}).get("own") or {}
        if o.get("step") == "planner" and j.get("stage") == "self" and k == o["t"] + 10:
            sh["A1.20"]["kind"] = "inf"
            holder["flip"] = k
        if holder.get("flip") and k == holder["flip"] + 8:
            LND.drift_seen(t, {"tick": k}, ["A1.%d 60 m from (0, 0) after 45 m" % (2 + i) for i in range(3)])
            holder["at"] = k
    holder.clear()
    t, lg, out = vrun(PS + 40, at_off(3, flip_then_pull))
    check("G24 the troops landed, then 3 land units drift within LND1_PULL_AFTER_S: the guard still fires (log, "
          "resend_at, latched), no ship line", t.ship_hand["A1.20"]["stage"] == "done" and LND.state(t).get("pulled")
          and any("LND1p: army pulled" in x and "(none left)" in x for x in lg) and t.resend_at == holder.get("at", -9) + 1
          and holder["at"] - holder["flip"] < LND.LND1_PULL_AFTER_S, ([x for x in lg if "LND1p" in x], holder, t.resend_at))
    lsrc = open(LND.__file__, encoding="utf-8").read()
    lua = open(os.path.join(os.path.dirname(LND.__file__), "twai_battle4f.lua"), encoding="utf-8").read()
    check("G22 switch LND1_OWN_PLANNER_ON default off (owner 08.12.; every scene here pins it True through vrun on=True); the bridge drops a planner unit on a move (planner-out order)",
          "\nLND1_OWN_PLANNER_ON = False" in lsrc and "local PLANNER_OUT = {move = true" in lua
          and "if planners[id] and (PLANNER_OUT[cmd]" in lua)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %r" % (e,))

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
