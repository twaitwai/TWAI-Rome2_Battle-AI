"""test_twai_lnd1rb_calm_1515.py - LND1 fix rule B (owner 15.12., game test 20261214_160005 battle 3): (1) while ships are with the
planner every drifted land unit gets its order EVERY tick (LND1_RB_RESEND_ON), a busy runner not; (2) the land situation: bad = the
ships wait at sea, a not beached planner ship is taken back, a beached one stays, calm again = hand-over (LND1_RB_CALM_ON); (3) the land
ratio (walls x1.3): not needed (1.2 up, 1.1 hysteresis) = hand-over only when calm, needed = at once, under 1.0 = land far, never wait
(LND1_RB_NEED_ON). Synthetic scenes, the measures are stubbed where a check is about the decision. Start: python twai_dev\\tests\\test_twai_lnd1rb_calm_1515.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
from types import SimpleNamespace

import twai_landing as LND  # noqa: E402
import twai_lastm as LM  # noqa: E402
import twai_posture as PO  # noqa: E402

LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_LAST_ON = False   # the last metre has its own tests (lnd1lm); here the hand-over goes straight to the planner

fails = []
num = [0]


def check(name, ok, info=""):
    num[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def un(uid, x, z, kind="inf", men=100):
    return {"id": uid, "x": float(x), "z": float(z), "kind": kind, "side": uid[0], "men": men, "routing": False,
            "type": "x", "visible": True, "bearing": 0.0}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}, "phase": "battle"}


def mk(siege=False):
    lg = []
    t = SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append, notes={},
                        ship_join={}, hopeless=False, cap=lambda n: True, siege_def=lambda: siege)
    return t, lg


def job(stage, step=None):
    j = {"stage": stage, "land": (0.0, 0.0), "q": (0.0, 0.0), "off": (50.0, 0.0), "t": 0}
    if stage == "self":
        j["own"] = {"step": step, "t": 0, "t0": 0, "p": (0.0, 0.0), "wait": step == "sea"}
    return j


def scene(tick, extra=()):
    return stt([un("A1.20", 0, 0, "ship"), un("A1.21", 0, 40, "ship"), un("A1.1", 300, 300), un("A1.2", 320, 300),
                un("A1.3", 340, 300), un("E1.1", 900, 900)] + list(extra), tick)


class Ex:
    def __init__(self, last):
        self.last, self.drift = dict(last), {"A1.1": [1, 0, (0, 0)]}


MODE = ["r1"]
RATIO = [None]
BAD = [""]
NEAR = [""]
_orig = {k: getattr(LND, k) for k in ("rb_mode", "_rb_bad_why", "_rb_near", "_his", "rb_role")}
_orig_ratio, _orig_beach = PO.ratio, LND.LM.beach


def stub():
    LND.rb_mode = lambda tac, st: {"mode": MODE[0], "share": 0.0, "n_foe": 0, "trn": set(), "tick": st["tick"]}
    LND._rb_bad_why = lambda tac, st: BAD[0]
    LND._rb_near = lambda tac, st: NEAR[0]
    PO.ratio = lambda tac, st: RATIO[0]


def unstub():
    for k, v in _orig.items():
        setattr(LND, k, v)
    PO.ratio = _orig_ratio
    LND.LM.beach = _orig_beach


def reset():
    MODE[0], RATIO[0], BAD[0], NEAR[0] = "r1", None, "", ""


def tick(t, n):
    """One tick of the Tactician hook (groups): the situation signals."""
    st = scene(n)
    LND.rb_calm(t, st)
    return st


def gate(t, st, uid="A1.21"):
    return LND.rb_gate(t, st, st["by_id"][uid], t.ship_hand[uid])


stub()
try:
    # ================= (1) per-tick resend in the busy window =================
    reset()
    t, lg = mk()
    LND.state(t)["busy"] = {"live": 10}
    LND.state(t)["rb_drift"] = {}
    st = scene(10)
    LND.rb_note_drift(t, st, LND.state(t), ["A1.1 54 m from (50, -170) after 49 m"])
    check("R1 a drifted unit is kept while the busy window is open, one log line", "A1.1" in LND.state(t)["rb_drift"]
          and sum("A1.1 drifted" in x for x in lg) == 1, lg)
    orders = {"A1.1": ("move", 50.0, -170.0, "run", 0.0), "A1.2": ("move", 60.0, -170.0, "run", 0.0)}
    ex = Ex({"A1.1": orders["A1.1"], "A1.2": orders["A1.2"]})
    LND.rb_resend(t, ex, st, orders)
    check("R2 the drifted unit's last order is dropped (the executor sends it again now), the other stays", "A1.1" not in ex.last
          and "A1.2" in ex.last, ex.last)
    ex.last["A1.1"] = orders["A1.1"]
    LND.state(t)["busy"]["live"] = 11
    LND.rb_resend(t, ex, scene(11), orders)
    check("R3 the next tick again (every tick, not once)", "A1.1" not in ex.last, ex.last)
    LND.rb_note_drift(t, scene(11), LND.state(t), ["A1.1 60 m from (50, -170) after 55 m"])
    check("R4 a second drift message of the same unit adds no second log line", sum("A1.1 drifted" in x for x in lg) == 1, lg)
    # busy runner / fight / keep
    LND.state(t)["rb_drift"].update({"A1.2": 10, "A1.3": 10})
    st12 = scene(12, [un("E1.2", 345, 300)])
    LND.state(t)["busy"]["live"] = 12
    run = ("move", 1.0, 1.0, "run", 0.0)
    LND.BUSY_SENT["A1.2"] = run
    orders = {"A1.1": ("move", 50.0, -170.0, "run", 0.0), "A1.2": run, "A1.3": ("move", 9.0, 9.0, "run", 0.0)}
    ex = Ex({k: ("move", 0.0, 0.0, "run", 0.0) for k in ("A1.1", "A1.2", "A1.3")})
    LND.rb_resend(t, ex, st12, orders)
    check("R5 a unit the busy run itself ordered this tick is not resent", "A1.2" in ex.last, ex.last)
    check("R6 a unit in a fight (enemy within LND1_BUSY_FOE_M) is not resent", "A1.3" in ex.last, ex.last)
    check("R6b the quiet drifted unit is", "A1.1" not in ex.last, ex.last)
    LND.BUSY_SENT.pop("A1.2", None)
    ex = Ex({"A1.1": ("move", 0.0, 0.0, "run", 0.0)})
    LND.rb_resend(t, ex, scene(12), {"A1.1": ("keep",)})
    check("R7 a unit with no order (keep) is not touched", "A1.1" in ex.last, ex.last)
    # window over
    ex = Ex({"A1.1": ("move", 0.0, 0.0, "run", 0.0)})
    n0 = len(lg)
    LND.rb_resend(t, ex, scene(40), {"A1.1": ("move", 50.0, -170.0, "run", 0.0)})
    check("R8 after the window the set is cleared, nothing dropped, one log line", "A1.1" in ex.last and not LND.state(t).get("rb_drift")
          and len(lg) == n0 + 1 and "busy window over" in lg[-1], lg[n0:])
    # R2 mode, switch off
    t2, lg2 = mk()
    MODE[0] = "r2"
    LND.state(t2)["busy"] = {"live": 10}
    LND.rb_note_drift(t2, scene(10), LND.state(t2), ["A1.1 54 m from (50, -170) after 49 m"])
    check("R9 rule B R2 (main force on water) is untouched: no resend set", not LND.state(t2).get("rb_drift"), lg2)
    MODE[0] = "r1"
    LND.LND1_RB_RESEND_ON = False
    try:
        LND.rb_note_drift(t2, scene(10), LND.state(t2), ["A1.1 54 m from (50, -170) after 49 m"])
        ex = Ex({"A1.1": ("move", 0.0, 0.0, "run", 0.0)})
        LND.rb_resend(t2, ex, scene(10), {"A1.1": ("move", 50.0, -170.0, "run", 0.0)})
        check("R10 switch off: nothing kept, nothing dropped", not LND.state(t2).get("rb_drift") and "A1.1" in ex.last, ex.last)
    finally:
        LND.LND1_RB_RESEND_ON = True
    # integration: hold_all -> busy_run -> rb_resend with a ship at the planner
    t3, lg3 = mk()
    t3.ship_hand["A1.21"] = job("self", "planner")
    LND.state(t3)["plan_t0"] = 5
    LND.state(t3)["plan_until"] = 60
    LND.state(t3)["rb_drift"] = {"A1.1": 10}
    ex = Ex({"A1.1": ("move", 50.0, -170.0, "run", 0.0)})
    stx = scene(12)
    LND.hold_all(t3, ex, stx, {"A1.1": ("move", 50.0, -170.0, "run", 0.0)})
    check("R11 through hold_all (the real hook): the planner ship opens the window, the drifted unit's order is dropped",
          "A1.1" not in ex.last, (ex.last, lg3))
    t3.ship_hand["A1.21"] = job("self", "sea")   # the ship left the planner; the tail is 3 s
    ex = Ex({"A1.1": ("move", 50.0, -170.0, "run", 0.0)})
    LND.hold_all(t3, ex, scene(40), {"A1.1": ("move", 50.0, -170.0, "run", 0.0)})
    check("R12 after the window (ship gone, tail over): no drop", "A1.1" in ex.last, ex.last)

    # ================= (2) bad situation: the ships wait at sea =================
    reset()
    LND.LND1_RB_NEED_ON = False   # the first version: only the bad signals
    t, lg = mk()
    t.ship_hand["A1.21"] = job("wait")
    st = tick(t, 10)
    check("C1 calm: the gate lets the ship go", gate(t, st) is True, lg)
    BAD[0] = "army power ratio 0.80, falling (0.95 20 s ago)"
    st = tick(t, 11)
    check("C2 bad: the gate says no, hand-over waits", gate(t, st) is False, lg)
    check("C3 log line 'land situation bad (<why>): ships wait at sea'", any("land situation bad (army power ratio 0.80" in x
                                                                         and x.endswith("ships wait at sea") for x in lg), lg)
    # a planner ship, not beached: taken back at its water point
    t.ship_hand["A1.20"] = job("self", "planner")
    t.hands_off.add("A1.20")
    LND.LM.beach = lambda tac, st_, u, j, o: False
    st = tick(t, 12)
    LND.own_step(t, st, st["by_id"]["A1.20"], t.ship_hand["A1.20"])
    o = t.ship_hand["A1.20"]["own"]
    check("C4 a planner ship that has not beached is taken back: step sea, waits, one move to its water point",
          o["step"] == "sea" and o["wait"] and t.extra_lines and t.extra_lines[-1].startswith("o=A1.20,move,50.0,0.0"), (o, t.extra_lines))
    check("C5 the army's orders go out again next tick (resend_at) and the log names the ship", t.resend_at == 13
          and any("ship A1.20 taken back from the game AI planner" in x for x in lg), (t.resend_at, lg))
    # a beached ship stays
    t.ship_hand["A1.21"] = job("self", "planner")
    LND.LM.beach = lambda tac, st_, u, j, o: True
    st = tick(t, 13)
    LND.own_step(t, st, st["by_id"]["A1.21"], t.ship_hand["A1.21"])
    check("C6 a beached ship stays with the planner (no take-back)", t.ship_hand["A1.21"]["own"]["step"] == "planner", t.ship_hand["A1.21"])
    LND.LM.beach = lambda tac, st_, u, j, o: False
    # calm again after LND1_RB_CALM_S
    BAD[0] = ""
    t.ship_hand["A1.21"] = job("wait")
    st = tick(t, 13 + LND.LND1_RB_CALM_S - 1)
    check("C7 still held until LND1_RB_CALM_S s without a bad signal", gate(t, st) is False, lg[-2:])
    st = tick(t, 13 + LND.LND1_RB_CALM_S + 1)
    check("C8 calm again: the gate lets the ship go", gate(t, st) is True, lg[-3:])
    check("C9 log line 'calm again: hand-over'", any("land situation calm again" in x and x.endswith("hand-over") for x in lg), lg)
    # the taken back ship re-hands over when calm
    t.ship_hand["A1.20"]["own"].update(step="sea", wait=True)
    st = tick(t, 40)
    LND.own_step(t, st, st["by_id"]["A1.20"], t.ship_hand["A1.20"])
    check("C10 the waiting ship goes to the planner again when calm", t.ship_hand["A1.20"]["own"]["step"] == "planner", t.ship_hand["A1.20"])
    # off and R2
    LND.LND1_RB_CALM_ON = False
    try:
        t4, lg4 = mk()
        t4.ship_hand["A1.21"] = job("wait")
        BAD[0] = "x"
        st = tick(t4, 10)
        check("C11 switch off: bad signals are ignored, the gate is as before (open)", gate(t4, st) is True and not lg4[:1] == ["x"], lg4)
    finally:
        LND.LND1_RB_CALM_ON = True
    t4, lg4 = mk()
    t4.ship_hand["A1.21"] = job("wait")
    MODE[0] = "r2"
    st = tick(t4, 10)
    check("C12 rule B R2 is untouched by the calm rule (no hold, no log)", not LND.rb_calm(t4, st) and not [x for x in lg4 if "situation" in x], lg4)
    MODE[0] = "r1"
    BAD[0] = ""
    t6, lg6 = mk()
    t6.ship_hand["A1.21"] = job("wait")
    a = LM.may_land(t6, tick(t6, 50), scene(50)["by_id"]["A1.21"])
    BAD[0] = "x"
    b = LM.may_land(t6, tick(t6, 51), scene(51)["by_id"]["A1.21"])
    check("C13 the last metre may start when calm, not while the situation is bad (may_land)", a is True and b is False, (a, b, lg6))
    BAD[0] = ""
    LND.LND1_RB_NEED_ON = True

    # ================= (3) the land ratio: needed or not =================
    def need(r, bad="", near="", siege=False, tt=None, n=10):
        reset()
        RATIO[0], BAD[0], NEAR[0] = r, bad, near
        tt = tt or mk(siege)
        t_, lg_ = tt
        t_.ship_hand.setdefault("A1.21", job("wait"))
        st_ = tick(t_, n)
        return t_, lg_, st_

    t, lg, st = need(1.3)
    check("N1 ratio 1.3 (not needed) and calm: hand-over", gate(t, st) is True, lg)
    check("N1b log 'not needed, ships land when calm'", any("land ratio 1.30 (walls x1.3: no): not needed, ships land when calm" in x for x in lg), lg)
    t, lg, st = need(1.3, near="A1.1 (line1) has an enemy 60 m away")
    check("N2 ratio 1.3 and not calm (enemy near the army): the ships wait", gate(t, st) is False, lg)
    check("N2b log names the reason", any("not needed, enemy near" in x and x.endswith("ships wait at sea") for x in lg), lg)
    t, lg, st = need(1.3, bad="army power ratio 0.9")
    check("N3 ratio 1.3 and a bad signal: the ships wait", gate(t, st) is False, lg)
    # the not needed ship troops are taken back from the planner when it turns un-calm
    t, lg, st = need(1.3)
    t.ship_hand["A1.20"] = job("self", "planner")
    LND.LM.beach = lambda *a: False
    NEAR[0] = "A1.1 (line1) has an enemy 60 m away"
    st = tick(t, 11)
    LND.own_step(t, st, st["by_id"]["A1.20"], t.ship_hand["A1.20"])
    check("N4 not needed: a planner ship goes back when the army is no longer calm", t.ship_hand["A1.20"]["own"]["step"] == "sea", lg)
    # hysteresis: after the not needed phase 1.15 is still not needed
    t, lg, st = need(1.3, near="A1.1 (line1) has an enemy 60 m away")
    RATIO[0] = 1.15
    st = tick(t, 11)
    check("N5 hysteresis: 1.15 after a not needed phase is still not needed (enemy near: wait)", gate(t, st) is False, lg)
    RATIO[0] = 1.05
    st = tick(t, 12)
    check("N6 ratio 1.05 (needed): the ships land at once even with the enemy near", gate(t, st) is True, lg)
    check("N6b log 'needed, ships land at once'", any("land ratio 1.05" in x and "needed, ships land at once" in x for x in lg), lg)
    t, lg, st = need(1.15, near="A1.1 (line1) has an enemy 60 m away")
    check("N7 ratio 1.15 without a not needed phase before: needed (under 1.2), lands", gate(t, st) is True, lg)
    t, lg, st = need(1.05, bad="x")
    check("N8 needed (1.05) and bad: waits for calm (the first rule)", gate(t, st) is False, lg)
    # walls
    t, lg, st = need(0.95, near="A1.1 (line1) has an enemy 60 m away", siege=True)
    check("N9 walls turn 0.95 into 1.24: not needed, the enemy is near: wait", gate(t, st) is False, lg)
    check("N9b the land ratio is 1.235 and the log says walls x1.3: yes", abs(LND._land_ratio(t, st)[0] - 1.235) < 1e-6
          and any("(walls x1.3: yes): not needed" in x for x in lg), (LND._land_ratio(t, st), lg))
    t, lg, st = need(0.95, near="A1.1 (line1) has an enemy 60 m away", siege=False)
    check("N9c without walls 0.95 is needed most: lands (far)", gate(t, st) is True and LND.state(t)["rb_cal"]["far"], lg)
    # far
    t, lg, st = need(0.8, bad="army power ratio 0.80, falling")
    check("N10 ratio 0.8 and a bad situation: the ships do not wait for calm, they land", gate(t, st) is True, lg)
    check("N10b log 'ships land far from the fight'", any("land ratio 0.80" in x and "land far" in x for x in lg), lg)
    calls = []
    real_sw = LND.switch_beach
    LND.switch_beach = lambda tac, st_, u, j, why, near=False, far=False: calls.append((u["id"], far)) or True
    try:
        t.ship_hand["A1.20"] = job("sail")
        t.ship_hand["A1.21"] = job("self", "last")
        LND.rb_far_ships(t, st)
        LND.rb_far_ships(t, st)
        check("N11 under 1.0 a sailing ship takes the far beach once (switch_beach far=True), a ship in its last metre is not touched",
              calls == [("A1.20", True)], calls)
        t.ship_hand["A1.22"] = job("self", "sea")
        t.ship_hand["A1.22"]["own"]["wait"] = True
        st22 = scene(10)
        st22["units"].append(un("A1.22", 0, 80, "ship"))
        st22["by_id"]["A1.22"] = st22["units"][-1]
        LND.rb_far_ships(t, st22)
        check("N11b a ship waiting at sea under TWAI also takes it", ("A1.22", True) in calls, calls)
        LND.LND1_RB_NEED_ON = False
        t5, lg5 = mk()
        t5.ship_hand["A1.20"] = job("sail")
        RATIO[0], BAD[0] = 0.8, ""
        tick(t5, 10)
        calls[:] = []
        LND.rb_far_ships(t5, scene(10))
        check("N12 NEED switch off: no far switch", not calls, calls)
        t5, lg5 = mk()
        t5.ship_hand["A1.21"] = job("wait")
        RATIO[0], NEAR[0], BAD[0] = 1.5, "x", ""
        st = tick(t5, 11)
        check("N13 NEED switch off: ratio and enemy near change nothing (only the bad signals)", gate(t5, st) is True, lg5)
    finally:
        LND.switch_beach = real_sw
        LND.LND1_RB_NEED_ON = True
    # ratio unknown: as before
    t, lg, st = need(None, near="x")
    check("N14 no ratio (no enemy power known): the old rule, the ship lands", gate(t, st) is True, lg)

    # ================= measures =================
    unstub()
    reset()
    PO.ratio = lambda tac, st: RATIO[0]
    LND._his = lambda tac, st: []
    t, lg = mk()
    t.with_role = lambda st_, *r: []
    t.own = lambda st_: []
    t.contacts = lambda u, foes: []
    t.losses = lambda uid, now, span=10: 0
    t.verdict = None
    t.ship_hand["A1.21"] = job("wait")
    out = []
    for n, r in enumerate([1.0, 0.95, 0.9, 0.85, 0.8]):   # one sample every 5 s
        RATIO[0] = r
        out.append(LND._rb_bad_why(t, scene(n * 5)))
    check("M1 power ratio under 1.0 and falling over 20 s is bad, not before", out[:4] == ["", "", "", ""] and "falling" in out[4], out)
    t, lg = mk()
    t.with_role = lambda st_, *r: []
    t.own = lambda st_: []
    t.contacts = lambda u, foes: []
    t.losses = lambda uid, now, span=10: 0
    t.verdict = None
    out = []
    for n, r in enumerate([0.7, 0.75, 0.8, 0.85, 0.9]):
        RATIO[0] = r
        out.append(LND._rb_bad_why(t, scene(n * 5)))
    check("M2 under 1.0 but rising is not bad", not any(out), out)
    t, lg = mk()
    t.with_role = lambda st_, *r: []
    t.own = lambda st_: []
    t.contacts = lambda u, foes: []
    t.losses = lambda uid, now, span=10: 0
    t.verdict = None
    out = []
    for n, r in enumerate([1.6, 1.5, 1.4, 1.3, 1.2]):
        RATIO[0] = r
        out.append(LND._rb_bad_why(t, scene(n * 5)))
    check("M3 falling but over 1.0 is not bad", not any(out), out)
    # enemy near
    LND._his = lambda tac, st: [un("E1.1", 340, 380)]
    LND.rb_role = lambda tac, st, u, foes: "line1" if u["id"] == "A1.3" else None
    t, lg = mk()
    t.own = lambda st_: [x for x in st_["units"] if x["id"] in ("A1.1", "A1.2", "A1.3")]
    check("M4 near-enemy check: an important own unit with an enemy within LND1_ABORT_FOE_M (the rule B abort distance)",
          "A1.3 (line1) has an enemy 80 m away" == LND._rb_near(t, scene(1)), LND._rb_near(t, scene(1)))
    LND._his = lambda tac, st: [un("E1.1", 340, 600)]
    check("M5 an enemy farther away: calm", LND._rb_near(t, scene(1)) == "", LND._rb_near(t, scene(1)))
finally:
    unstub()
    reset()

print("RESULT lnd1rb_calm_1515: %s (%d checks, %d failed)" % ("OK" if not fails else "FAIL", num[0], len(fails)))
raise SystemExit(len(fails))
