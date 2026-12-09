"""test_twai_lnd1j.py - LND1 fix 08.12. (9) (owner 08.12.): the landing probe tries three ways per ship, in this order,
and stops at the first landing (kind flip ship -> inf): A the web ship_controller snippet and B the E3 Beach_Ship
waypoints in the bridge (twai_battle4f.lua lnd2), C the game AI planner in Python (twai_landing LND1_PROBE_PLANNER_ON,
only with the owner's general LND1_OWN_PLANNER_ON off): pull guard LND1_PROBE_PULL_N 1, one retry after
LND1_PROBE_RETRY_S, LND1_PROBE_PLAN_MAX_S, never a release; the bridge re-takes every scripted unit every tick while one
is with the planner. Also the log time bug "did not land in 0 s of the landing probe" (20261208_182349).
Scene: village roman_minor_port_b (as test_twai_lnd1g).
Start: python twai_dev\\tests\\test_twai_lnd1j.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import math
import os
import sys

sys.path.insert(0, os.path.join(_twaipath.TESTS, "testtools"))
import twai_proxyfight as PF  # noqa: E402
import twai_landing as LND  # noqa: E402
LND.LND1_PROBE_SKIP_ON = False   # fix 09.12. (15): these checks pin the probe path; way C at once: test_twai_lnd1n.py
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
SHIP0 = (486.0, 251.0)   # A1.20 in battle D of the owner game test 07.12.


def vun(uid, typ, x, z, kind):
    u = PF.un(uid, typ, x, z, kind=kind)
    u["general"] = False
    return u


def vrun(ticks, hook, own_on=False, probe_on=True):
    """Village defence, full Tactician.step, the module's switch defaults unless given. Returns (t, logs, {tick: lines})."""
    o0, p0 = LND.LND1_OWN_PLANNER_ON, LND.LND1_PROBE_PLANNER_ON
    LND.LND1_OWN_PLANNER_ON, LND.LND1_PROBE_PLANNER_ON = own_on, probe_on
    own = [vun("A1.%d" % (2 + i), "Rom_Hastati", PZ[0] - 40 + 20 * i, PZ[1] + 20, "inf") for i in range(5)]
    sh = {"A1.20": vun("A1.20", "3c_Aux_Archers", SHIP0[0], SHIP0[1], "ship")}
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
            _plan, abil = t.step(PF.mkst(own + list(sh.values()) + his, k), {})
            out[k] = list(abil or [])
    finally:
        LND.LND1_OWN_PLANNER_ON, LND.LND1_PROBE_PLANNER_ON = o0, p0
    return t, lg, out


def at_off(k0, then=None):
    """The ship stands at its water point from tick k0; then(t, k, ships) for later ticks."""
    def h(t, k, sh):
        j = t.ship_hand.get("A1.20")
        if j and k == k0:
            sh["A1.20"]["x"], sh["A1.20"]["z"] = j["off"]
        if then and k > k0:
            then(t, k, sh)
    return h


def every(out, word, who="o=A1.20,"):
    return [(k, x) for k in sorted(out) for x in out[k] if word in x and x.startswith(who)]


def land_tick(out):
    ln = every(out, ",land,")
    return ln[0][0] if ln else None


def pulls(holder, n_max, ids=("A1.2",)):
    """then(): 5 s after each planner hand-over of A1.20 the commander passes drift resends of these units (at most
    n_max times); holder gets the ticks."""
    def h(t, k, sh):
        o = (t.ship_hand.get("A1.20") or {}).get("own") or {}
        if o.get("step") == "planner" and k == o["t"] + 5 and len(holder) < n_max:
            holder.append(k)
            LND.drift_seen(t, {"tick": k}, ["%s 60 m from (0, 0) after 45 m" % x for x in ids])
    return h


PS = LND.LND1_PROBE_S
NO_REL = lambda out: not [x for k in out for x in out[k] if ",release" in x]  # noqa: E731
try:
    print("--- switches")
    check("J1 defaults: probe way C on, the owner's general planner off, LND1_PULL_N 3 kept, way C N 1, retry 60 s, "
          "90 s, Python waits the bridge cap + 15 s",
          LND.LND1_PROBE_PLANNER_ON is True and LND.LND1_OWN_PLANNER_ON is False and LND.LND1_PULL_N == 3
          and LND.LND1_PROBE_PULL_N == 1 and LND.LND1_PROBE_RETRY_S == 60 and LND.LND1_PROBE_PLAN_MAX_S == 90
          and LND.LND1_PROBE_S == LND.LND1_PROBE_MAX_S + 15)

    print("--- way C after the bridge's ways A and B")
    t, lg, out = vrun(PS + 20, at_off(3))
    j, k0 = t.ship_hand["A1.20"], land_tick(out)
    df = every(out, ",defend,")
    f = df[0][1].split(",") if df else []
    check("J2 LND1_PROBE_S after the land line: one defend line for the ship at its land point, no sea move",
          k0 is not None and len(df) == 1 and df[0][0] - k0 == PS and len(f) == 5
          and d((float(f[2]), float(f[3])), j["land"]) < 0.1 and not [x for x in every(out, ",move,") if x[0] > k0],
          (k0, df))
    check("J3 log LND1p: way C, the ship only, no release, guard 1 drifting, per-tick retake",
          any("LND1p: ship A1.20 way C: " in x and "handed to the game AI planner" in x and "no release" in x
              and "(1 drifting" in x and "every tick" in x for x in lg), [x for x in lg if "LND1p" in x][-2:])
    check("J4 log time fixed: 'did not land in %d s of the landing probe' shows LND1_PROBE_S, never 0 s" % PS,
          any("did not land in %d s of the landing probe" % PS in x for x in lg)
          and not any("did not land in 0 s" in x for x in lg), [x for x in lg if "did not land" in x])
    check("J5 no release line, the ship stays in stage self with own step planner",
          NO_REL(out) and j["stage"] == "self" and j["own"]["step"] == "planner", (j["stage"], j.get("own")))

    print("--- way C only with LND1_PROBE_PLANNER_ON")
    t, lg, out = vrun(PS + 10, at_off(3), probe_on=False)
    j, k0 = t.ship_hand["A1.20"], land_tick(out)
    mv = [x for x in every(out, ",move,") if k0 is not None and x[0] > k0]
    check("J6 switch off: no defend line, one move to the water point at the probe end, step sea",
          not every(out, ",defend,") and len(mv) == 1 and mv[0][0] - k0 == PS and j["own"]["step"] == "sea", mv)
    check("J7 switch off, sea log with the right time (bug: 'did not land in 0 s')",
          any("LND1s: ship A1.20 did not land in %d s of the landing probe" % PS in x for x in lg),
          [x for x in lg if "did not land" in x])
    t, lg, out = vrun(PS + 10, at_off(3), own_on=True)
    check("J8 the owner's general switch on: the old fallback (no 'way C', guard LND1_PULL_N 3)",
          len(every(out, ",defend,")) == 1 and any("handed to the game AI planner" in x and "(3 drifting" in x
                                                   and "way C" not in x for x in lg), [x for x in lg if "LND1p" in x])

    print("--- way C pull guard (N 1), one retry")
    holder = []
    t, lg, out = vrun(PS + 5 + LND.LND1_PROBE_RETRY_S + 20, at_off(3, pulls(holder, 1)))
    j, s = t.ship_hand["A1.20"], LND.state(t)
    at = holder[0] if holder else -99
    mv = [x for x in every(out, ",move,") if x[0] >= at]
    df = every(out, ",defend,")
    check("J9 one drifting land unit: at once one move to the water point (planner out)",
          len(mv) == 1 and mv[0][0] == at and d(tuple(float(v) for v in mv[0][1].split(",")[2:4]), j["off"]) < 1.0,
          (mv, holder))
    check("J10 log LND1p: army pulled, way C is tried once more in LND1_PROBE_RETRY_S, not latched",
          any("LND1p: army pulled" in x and "A1.20 back to TWAI" in x and "tried once more in %d s" % LND.LND1_PROBE_RETRY_S
              in x for x in lg) and not s.get("pulled") and s.get("c_pulls") == 1, [x for x in lg if "LND1p" in x])
    check("J11 the retry: one new defend line exactly LND1_PROBE_RETRY_S after the pull, none before",
          len(df) == 2 and df[1][0] == at + LND.LND1_PROBE_RETRY_S, (df, at))
    check("J12 retry log: way C: retry after the army pull", any("LND1p: ship A1.20 way C: retry after the army pull" in x
                                                                  for x in lg), [x for x in lg if "LND1p" in x][-2:])
    holder2 = []
    rn0, LND.LND1_PROBE_RETRY_N = LND.LND1_PROBE_RETRY_N, 1   # fix 08.12. (10): 2 retries now (test_twai_lnd1k); latch
    try:
        t, lg, out = vrun(PS + 5 + LND.LND1_PROBE_RETRY_S + 5 + 30, at_off(3, pulls(holder2, 2)))
    finally:
        LND.LND1_PROBE_RETRY_N = rn0
    j, s = t.ship_hand["A1.20"], LND.state(t)
    check("J13 second pull after the retry: latched, the ship stays at sea, no third defend line",
          len(holder2) == 2 and s.get("pulled") is True and len(every(out, ",defend,")) == 2 and j["own"]["step"] == "sea"
          and any("no ship goes to the game AI planner again" in x for x in lg), (holder2, every(out, ",defend,")))
    check("J14 never a release line through both pulls", NO_REL(out))
    holder3 = []
    t, lg, out = vrun(PS + 20, at_off(3, pulls(holder3, 1, ids=("A1.20",))))
    check("J15 the ship's own drift is not counted (N 1): no pull", len(holder3) == 1 and not LND.state(t).get("c_pulls")
          and t.ship_hand["A1.20"]["own"]["step"] == "planner", (holder3, LND.state(t).get("c_pulls")))
    holder4 = []
    t, lg, out = vrun(PS + 20, at_off(3, pulls(holder4, 1)), own_on=True)
    check("J16 the general switch keeps N 3: one drifting unit is no pull there",
          len(holder4) == 1 and not LND.state(t).get("c_pulls") and t.ship_hand["A1.20"]["own"]["step"] == "planner")

    print("--- way C time limit")
    t, lg, out = vrun(PS + LND.LND1_PROBE_PLAN_MAX_S + 10, at_off(3))
    j, k0 = t.ship_hand["A1.20"], land_tick(out)
    mv = [x for x in every(out, ",move,") if k0 is not None and x[0] > k0]
    check("J17 not landed in LND1_PROBE_PLAN_MAX_S (90): one move to the water point, log, no release",
          len(mv) == 1 and mv[0][0] - k0 == PS + LND.LND1_PROBE_PLAN_MAX_S and j["own"]["step"] == "sea" and NO_REL(out)
          and any("did not land in %d s with the game AI planner" % LND.LND1_PROBE_PLAN_MAX_S in x for x in lg), mv)

    print("--- the bridge (twai_battle4f.lua)")
    lua = open(os.path.join(os.path.dirname(LND.__file__), "twai_battle4f.lua"), encoding="utf-8").read()
    blk = lua[lua.find("local lnd2 = {"):lua.find("local function exec(f)")]
    wa, wb = blk[blk.find("lnd2.way_a = function"):blk.find("lnd2.b_next = function")], \
        blk[blk.find("lnd2.way_b = function"):blk.find("lnd2.c = function")]
    check("J18 way A: army:ships() once, create_ship_controller, add_ships else add_units, take_control, goto, each "
          "logged 'way A <call> -> ok|error', ends at the first error",
          all(x in wa for x in ("army:ships()", "army:create_ship_controller()", "sc:add_ships(u)", "sc:add_units(u)",
                                "sc:take_control()", "sc:goto_location(zvec(p.lx, p.lz), true)",
                                'lnd2.call(id, "A", "create_ship_controller"', "if not ok then return false end"))
          and 'log(string.format("LND2probe: %s way %s %s -> %s", id, way, label, txt))' in blk
          and 'txt = "error " .. tostring(r)' in blk)
    check("J19 way B: own controller back, loose_formation(false), sea waypoints, final goto inland, is_idle or "
          "idle_s, the old 81 m stop logged, dismount once",
          all(x in wa + wb + blk for x in ('"take_control (own unit controller back)"', "p.uc:loose_formation(false)",
                                           "p.wp[k] = {", "p.qx + ix * lnd2.inland", 'safe_call(e.u, "is_idle") == true',
                                           "stop_m = 81", "old %d m stop",
                                           'change_behaviour_active("dismount", true) once')), None)
    check("J20 fix (11): order B, B2, C: way A skipped with one log line, way B, then way B2 attack_location (beach (v), "
          "(v, true), land point), the end logs 'way C next'; the flip log",
          'way A skipped (create_ship_controller does not exist in Rome II, game test "' in blk
          and "if not lnd2.way_a(id, p) then" not in blk
          and blk.find("way A skipped") < blk.find("if not lnd2.way_b(id, p) then lnd2.way_b2(", blk.find("lnd2.start"))
          and 'lnd2.way_b2(id, p, string.format("way B dismount without a flip' in blk
          and "p.uc:attack_location(zvec(tx, tz), true)" in blk and "p.uc:attack_location(zvec(tx, tz))" in blk
          and 'lnd2.call(id, "B2"' in blk and "b2_s = 20" in blk and "p.fin[1], p.fin[2]" in blk
          and blk.find("lnd2.way_b = function") < blk.find("lnd2.way_b2 = function") < blk.find("lnd2.c = function")
          and "way C next: Python hands the ship alone" in blk and "LND2probe: %s ship -> %s in way %s" in blk)
    check("J21 way C per-tick retake: every tick, while any unit is with the planner, planner_retake, on and off logged",
          "local who = next(planners)" in blk and "planner_retake()" in blk and "pcall(lnd2.retake)" in blk
          and "way C per-tick retake on" in blk and "way C per-tick retake off" in blk)
    check("J22 never a release in the probe, version note (12) in the load line (B2 off, crash), way C 3 tries",
          "release_control" not in blk and ":release" not in blk
          and "LND2probe 2026-12-09 (12): B2 off (crash)" in lua and "lnd2.c(id, p, \"way B did not land the ship\")" in lua
          and LND.LND1_PROBE_RETRY_N == 3)
    check("J23 Python waits longer than the bridge's cap for ways B and B2",
          "max_s = %d," % LND.LND1_PROBE_MAX_S in blk and PS > LND.LND1_PROBE_MAX_S)
except Exception as e:  # noqa: BLE001
    import traceback
    traceback.print_exc()
    fails.append("exception %r" % (e,))

print("RESULT %d checks failed: %s" % (len(fails), ", ".join(fails) if fails else "OK"))
sys.exit(len(fails))
