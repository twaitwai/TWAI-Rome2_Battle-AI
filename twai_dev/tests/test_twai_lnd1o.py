"""test_twai_lnd1o.py - LND1 fix 09.12. (16) (session 20261209_030148).
A. LND1_PLAN_SHARE_ON: ships whose land points lie within LND1_PLAN_SHARE_M (90) share the planner's one defend point (the village
   ship waited all battle because LND1_SPACE_ON put the beach points 40 m apart); farther apart: the old rule.
B. LND1_PULL_OWN_ON: a land unit whose TWAI order target changed since the guard window opened is no pull (city A1.8 sent east
   by TWAI); real pulls (unchanged or no TWAI order) still count.
Start: python twai_dev\tests\test_twai_lnd1o.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import types

import twai_landing as LND  # noqa: E402
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
LND.LND1_RULEB_ON = False   # LND1 fix 13.12.: these checks pin the old pull guard (rule B has its own test, test_twai_lnd1rb.py)

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


def mk():
    lg = []
    t = types.SimpleNamespace(ship_hand={}, extra_lines=[], line_pass=set(), hands_off=set(), resend_at=0, log=lg.append,
                              ship_join={})
    return t, lg


def ship_job(land):
    return {"stage": "self", "own": {"step": "planner"}, "land": land}


def un(uid, x, z, kind="inf", side="A"):
    return {"id": uid, "x": x, "z": z, "kind": kind, "side": side}


def stt(units, tick):
    return {"tick": tick, "units": units, "by_id": {u["id"]: u for u in units}}


# ---- A. shared planner ------------------------------------------------------------------------------------------------
check("A0 switches default on", LND.LND1_PLAN_SHARE_ON and LND.LND1_PLAN_SHARE_M == 90.0 and LND.LND1_PULL_OWN_ON)
t, lg = mk()
t.ship_hand["A1.20"] = ship_job((0.0, 0.0))
new = ship_job((80.0, 0.0))
check("A1 second ship 80 m away joins the planner", LND._plan_free(t, new))
check("A2 its defend point is the first ship's land point", LND._plan_land(t, new) == (0.0, 0.0))
far = ship_job((200.0, 0.0))
check("A3 a ship 200 m away does not join", not LND._plan_free(t, far))
check("A4 an alone ship keeps its own point", LND._plan_land(types.SimpleNamespace(ship_hand={}), far) == (200.0, 0.0))
t2, _ = mk()
t2.ship_hand["A1.20"] = ship_job((0.0, 0.0))
check("A5 ship 25 m away joins (old rule too)", LND._plan_free(t2, ship_job((25.0, 0.0))))
LND.LND1_PLAN_SHARE_ON = False
try:
    check("A6 switch off: 80 m apart waits as before", not LND._plan_free(t2, ship_job((80.0, 0.0))))
    check("A7 switch off: own land point", LND._plan_land(t2, ship_job((80.0, 0.0))) == (80.0, 0.0))
finally:
    LND.LND1_PLAN_SHARE_ON = True
t3, _ = mk()
t3.ship_hand["A1.20"] = ship_job((0.0, 0.0))
t3.ship_hand["A1.21"] = ship_job((85.0, 0.0))
check("A8 a third ship must be within the limit of every ship with the planner",
      not LND._plan_free(t3, ship_job((-20.0, 0.0))))

# ---- B. pull guard ignores TWAI's own order changes ------------------------------------------------------------------
class Ex:
    def __init__(self):
        self.last = {}


def window(own=True):
    t, lg = mk()
    ship = {"id": "A1.17", "x": 500.0, "z": 500.0, "kind": "ship", "side": "A"}
    j = ship_job((0.0, 0.0))
    j.update(stage="self", own={"step": "probe", "t": 1, "t0": 1, "p": (500.0, 500.0)})
    t.ship_hand["A1.17"] = j
    units = [ship, un("A1.8", -120, 75), un("A1.1", 45, -170), un("A1.3", 10, 10)]
    LND._plan_start(t, stt(units, 10), ship, j, j["own"], "test")
    return t, lg, LND.state(t), Ex()


def drift(t, s, uid, x, z, tick, msg):
    units = [un("A1.17", 500, 500, "ship"), un(uid, x, z)]
    LND.drift_seen(t, stt(units, tick), [msg])


t, lg, s, ex = window()
check("B1 guard window opened with own-order records", s.get("plan_t0") == 10 and s.get("own_chg") == set())
ex.last["A1.8"] = ("move", -120.0, 75.0)
LND.hold_all(t, ex, stt([], 11), {"A1.8": ("move", -15.0, 5.0)})
check("B2 TWAI sent A1.8 to a new move target: marked", "A1.8" in s["own_chg"], s.get("own_chg"))
drift(t, s, "A1.8", 26, 40, 12, "A1.8 146 m from (-120, 75) after 118 m")
check("B3 its drift is no pull", "A1.8" not in (s.get("drift") or {}), s.get("drift"))
check("B4 log says TWAI sent it a new target", any("ignores the drift of A1.8" in x and "new order target" in x for x in lg), lg[-2:])
s["drift"] = {"A1.8": 12}
LND.pull_check(t, stt([un("A1.17", 500, 500, "ship"), un("A1.8", 26, 40)], 13))
check("B5 pull_check does not count a marked unit", not s.get("pulled") and not t.__dict__.get("x"), s.get("pulled"))

t, lg, s, ex = window()
ex.last["A1.8"] = ("move", -120.0, 75.0)
LND.hold_all(t, ex, stt([], 11), {"A1.8": ("move", -120.0, 75.0)})
check("B6 the same order again is no change", "A1.8" not in s["own_chg"], s.get("own_chg"))
LND.hold_all(t, ex, stt([], 12), {"A1.8": ("attack", "E1.13")})
check("B7 a new attack order is a change", "A1.8" in s["own_chg"])
LND.hold_all(t, ex, stt([], 12), {"A1.9": ("keep",)})
check("B8 keep is no change", "A1.9" not in s["own_chg"])

t, lg, s, ex = window()
drift(t, s, "A1.1", -17, -145, 14, "A1.1 71 m from (50, -170) after 43 m")
check("B9 real pull, no TWAI order at all (general A1.1): still counts", "A1.1" in (s.get("drift") or {}), s.get("drift"))
ex.last["A1.3"] = ("move", 0.0, 0.0)
LND.hold_all(t, ex, stt([], 11), {"A1.3": ("move", 0.0, 0.0)})
drift(t, s, "A1.3", 90, 10, 14, "A1.3 90 m from (0, 0) after 60 m")
check("B10 real pull with an unchanged TWAI order: still counts", "A1.3" in (s.get("drift") or {}), s.get("drift"))
LND.pull_check(t, stt([un("A1.1", -17, -145), un("A1.3", 90, 10)], 15))
check("B11 two real pulls: army pulled (way C: first pull, one retry)", s.get("c_pulls") == 1 or s.get("pulled") is True, s)

LND.LND1_PULL_OWN_ON = False
try:
    t, lg, s, ex = window()
    ex.last["A1.8"] = ("move", -120.0, 75.0)
    LND.hold_all(t, ex, stt([], 11), {"A1.8": ("move", -15.0, 5.0)})
    check("B12 switch off: nothing recorded", "A1.8" not in s.get("own_chg", set()))
    drift(t, s, "A1.8", 26, 40, 12, "A1.8 146 m from (-120, 75) after 118 m")
    check("B13 switch off: the old count", "A1.8" in (s.get("drift") or {}), s.get("drift"))
finally:
    LND.LND1_PULL_OWN_ON = True
t, lg, s, ex = window()
LND.hold_all(t, ex, stt([], 11), {"A1.5": ("move", 1.0, 1.0)})
LND.hold_all(t, ex, stt([], 12), {"A1.5": ("move", 60.0, 1.0)})
check("B14 no executor record: the first order seeds, the next change marks", "A1.5" in s["own_chg"])
t, lg, s, ex = window()
s2 = None
check("B15 hold_all without state never raises", LND.hold_all(types.SimpleNamespace(log=lg.append), ex, {}, {"A1.1": ("keep",)}) == {"A1.1": ("keep",)})

print("RESULT: %d fails" % len(fails))
raise SystemExit(len(fails))
