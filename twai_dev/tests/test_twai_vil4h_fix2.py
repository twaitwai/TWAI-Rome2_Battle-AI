"""test_twai_vil4h_fix2.py - VIL4h fix 09.12.: (1) LND1_HOLD_ALL_ON hold for order-less land units before a way C
hand-over, (2) VIL4H_GEN_NORMAL_OFF_ON no general hammer at battle state normal, (3) VIL4H_BOX_KEEP_ON the general guard
box leaves VIL4e entry holders in their slots. Stub objects only."""
import _twaipath  # noqa: F401,E402
import twai_landing as LND
LND.LND1_PULL_TEST_FILE = "twai_test_pullfree_never.txt"   # the owner's test file in the game folder must not change this test
import twai_vildef as VD

fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


class Tac:
    def __init__(self):
        self.logs = []
        self.ship_hand = {}
        self._lnd1 = {}
        self.battle = {"ai": "defender"}

    def log(self, m):
        self.logs.append(m)

    def own(self, st):
        return [u for u in st["units"] if u["side"] == "A"]


class Ex:
    def __init__(self, last):
        self.last = last


def U(uid, x=0.0, z=0.0, side="A", kind="inf", routing=False):
    return {"id": uid, "side": side, "kind": kind, "x": x, "z": z, "routing": routing}


# ---- (1) hold_all
st = {"units": [U("A1.1", 10, 20, kind="cav"), U("A1.2"), U("A1.3"), U("A1.20", kind="ship"), U("A1.5", routing=True),
                U("E1.1", side="E")]}
t = Tac()
orders = {"A1.2": ("move", 1.0, 1.0, "run")}
t._lnd1["hold_due"] = True
out = LND.hold_all(t, Ex({"A1.3": ("halt",)}), st, orders)
check("1 general without an order gets a hold", out.get("A1.1", (None,))[0] == "halt")
check("1 hold is at the unit's own spot", out["A1.1"][1:3] == (10.0, 20.0))
check("1 unit with an order in this tick keeps it", out["A1.2"][0] == "move")
check("1 unit already in ex.last gets nothing", "A1.3" not in out)
check("1 ship gets nothing", "A1.20" not in out)
check("1 routing unit gets nothing", "A1.5" not in out)
check("1 enemy gets nothing", "E1.1" not in out)
check("1 log line names the unit", any("LND1p: 1 units without an order get a hold" in m and "A1.1" in m for m in t.logs),
      t.logs)
check("1 flag is consumed (no second hold)", "hold_due" not in t._lnd1)
st2 = {"units": [U("A1.9")]}
check("1 no flag, no hold", "A1.9" not in LND.hold_all(t, Ex({}), st2, {}))
t2 = Tac()
t2._lnd1["hold_due"] = True
LND.LND1_HOLD_ALL_ON = False
check("1 switch off: no hold", "A1.9" not in LND.hold_all(t2, Ex({}), st2, {}))
LND.LND1_HOLD_ALL_ON = True
t3 = Tac()
t3._lnd1["hold_due"] = True
check("1 hold line is a walk move line", __import__("twai_exec").fmt("A1.9", ("halt", 5.0, 6.0)).startswith("o=A1.9,move,5.0,6.0,walk"))
check("1 error never raises", LND.hold_all(t3, None, st2, {}) == {})

# ---- (3) box_drop
free = [U("A1.4"), U("A1.11"), U("A1.12")]
V = VD._V()
real_def, real_state = VD.defending, V.state
VD.defending = lambda tac: True
V.state = lambda tac: {"vil4e": {"on": True, "hold": {"A1.4": 1, "A1.11": 2}}}
try:
    left = [a["id"] for a in VD.box_drop(Tac(), free)]
    check("3 holders are dropped from the box", left == ["A1.12"], left)
    VD.VIL4H_BOX_KEEP_ON = False
    check("3 switch off: all stay", len(VD.box_drop(Tac(), free)) == 3)
    VD.VIL4H_BOX_KEEP_ON = True
    VD.defending = lambda tac: False
    check("3 no village defence: all stay", len(VD.box_drop(Tac(), free)) == 3)
    VD.defending = lambda tac: True
    V.state = lambda tac: 1 / 0
    check("3 error keeps the list", len(VD.box_drop(Tac(), free)) == 3)
finally:
    VD.defending, V.state = real_def, real_state

# ---- (2) hammer at normal
real = {k: getattr(VD, k) for k in ("mem", "_mode", "_VS", "_live", "_gen_fit", "_pick", "_cm")}
picked = []
VD.mem = lambda tac: {"gen": None}
VD._mode = lambda tac: "normal"


class VS:
    def entries(self, *a):
        return []


VD._VS = lambda: VS()
VD._live = lambda foes: []
VD._gen_fit = lambda *a: None
VD._pick = lambda *a, **k: (picked.append(1) or (None, None))
VD._cm = lambda: 10.0
try:
    tac = Tac()
    g = U("A1.1")
    s_ = {"units": [g]}
    VD._hammer(tac, s_, {}, None, g, [], 5)
    check("2 normal, switch on: no pick (no hammer)", not picked)
    VD.VIL4H_GEN_NORMAL_OFF_ON = False
    try:
        VD._hammer(tac, s_, {}, None, g, [], 5)
    except Exception:  # noqa: BLE001
        pass
    check("2 normal, switch off: old branch runs (pick reached)", bool(picked))
    VD.VIL4H_GEN_NORMAL_OFF_ON = True
    picked.clear()
    VD._mode = lambda tac: "critical"
    VD._hammer(tac, s_, {}, None, g, [], 5)
    check("2 critical: pick reached", bool(picked))
    picked.clear()
    VD._mode = lambda tac: "lost"
    VD._hammer(tac, s_, {}, None, g, [], 5)
    check("2 lost: pick reached", bool(picked))
finally:
    for k, v in real.items():
        setattr(VD, k, v)

print("RESULT %d fails" % len(fails))
raise SystemExit(len(fails))
