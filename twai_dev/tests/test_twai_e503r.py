"""test_twai_e503r.py - E503R: when the orders file cannot be written (OSError, diag E503) the lost orders go out again
next tick (twai_exec.Executor.forget, hook in the twai_general2 main loop, switch twai_exec.E503R_ON). Owner game test
07.12. (session 20261207_011840, battle C, 02:24:26): one orders file was lost and its orders never went out again,
because Executor.last already held them. Deployment: testdata/gt1_deploy_state.txt.
Start: python twai_dev\tests\test_twai_e503r.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import inspect
import os
import tempfile

import twai_exec as X
import twai_general2 as G2
import twai_paths as P
import twai_tactics as T

HERE = os.path.dirname(os.path.abspath(__file__))
MOD_CODE = os.path.dirname(os.path.abspath(P.__file__))
DB = T.UnitDB(os.path.join(MOD_CODE, "twai_units.json"))
fails = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  " + str(info)))
    if not ok:
        fails.append(name)


with open(os.path.join(HERE, "testdata", "gt1_deploy_state.txt"), "r", encoding="utf-8") as f:
    ST = X.parse_state(f.read())
US = [u["id"] for u in ST["units"] if u["side"] != "E"]
EN = [u["id"] for u in ST["units"] if u["side"] == "E"]
ORDERS = {US[0]: ("move", 100.0, 50.0, "walk"), US[1]: ("attack", EN[0]), US[2]: ("halt",)}


def main_loop_write(cmd, lines, fail, on=True):
    """The E503 branch of the twai_general2 main loop (same calls as the hook)."""
    logs = []
    old = X.E503R_ON
    X.E503R_ON = on
    try:
        try:
            if fail:
                raise PermissionError(13, "file in use")
        except OSError:
            if X.E503R_ON:
                logs.append("E503R: orders file not written, %d unit orders go out again next tick"
                            % cmd.ex.forget(lines))
    finally:
        X.E503R_ON = old
    return logs


# --- 1. switch and hook
check("switch E503R_ON default True", "\nE503R_ON = True" in open(X.__file__, encoding="utf-8").read()
      and X.E503R_ON is True)
src = inspect.getsource(G2.main)
i0 = src.find("X.write_orders(orders_path, seq, lines, hb=")   # WDG1: the heartbeat argument
i1 = src.find("except Exception", i0)
hook = src[i0:i1]
check("hook in the main loop: E503 branch calls cmd.ex.forget(lines) behind E503R_ON",
      i0 > 0 and "diag.error(\"E503\"" in hook and "if X.E503R_ON" in hook and "cmd.ex.forget(lines)" in hook, hook)
check("hook at most 12 lines (WDG1 added two)", 0 < len([l for l in hook.splitlines() if l.strip()]) <= 12, hook)

# --- 2. Executor.forget
ex = X.Executor()
l1 = ex.order_lines(ST, ORDERS)
check("first tick: three order lines", len(l1) == 3, l1)
check("same orders next tick: nothing sent (changed orders only)", ex.order_lines(ST, ORDERS) == [])
n = ex.forget(l1)
check("forget returns the three units", n == 3, n)
check("forget drops them from last", not any(u in ex.last for u in US[:3]), ex.last)
l2 = ex.order_lines(ST, ORDERS)
check("next tick after forget: the same three lines go out again", sorted(l2) == sorted(l1), l2)
check("then quiet again", ex.order_lines(ST, ORDERS) == [])
check("forget of an empty or None list: 0", ex.forget([]) == 0 and ex.forget(None) == 0)
check("forget ignores lines without o= and unknown units",
      ex.forget(["cap=guard", "o=A9.9,halt", "seq=3"]) == 0 and len(ex.last) == 3)
ex2 = X.Executor()
ex2.order_lines(ST, ORDERS)
check("forget only the lost lines: other units stay sent",
      ex2.forget([l1[0]]) == 1 and US[0] not in ex2.last and US[1] in ex2.last and US[2] in ex2.last)
check("a skirmish line (o=ID,skirmish,1) forgets the unit's order too (it goes out again, harmless)",
      ex2.forget(["o=%s,skirmish,1" % US[1]]) == 1 and US[1] not in ex2.last)

# --- 3. full Commander tick, switch on and off
for on in (True, False):
    with tempfile.TemporaryDirectory() as d:
        cm = G2.Commander(G2.NoBackend(), DB, d, lambda s: None, G2.NullDiag())
        ok, la, lb, lc = True, [], [], []
        try:
            for tick in range(1, 5):
                cm.tick(dict(ST, tick=tick, phase="deploy"))
            la = cm.tick(dict(ST, tick=5, phase="deploy")) or []
            sent = dict(cm.ex.last)
            lg = main_loop_write(cm, list(sent and ["o=%s,x" % u for u in sent]), True, on)
            lb = cm.tick(dict(ST, tick=6, phase="deploy")) or []
            lc = main_loop_write(cm, ["o=A1.1,halt"], False, on)
        except Exception as e:  # noqa
            ok = e
        check("full Commander.tick (Tactician.step) with a lost write, switch %s: no error" % ("on" if on else "off"),
              ok is True, ok)
        if on:
            check("switch on: an E503R log line names the forgotten units", lg and "E503R:" in lg[0]
                  and ("%d unit orders" % len(sent)) in lg[0], (lg, len(sent)))
            check("switch on: the forgotten units get their orders again next tick",
                  len(sent) == 10 and len(lb) >= 10 and {l[2:].split(",", 1)[0] for l in lb} >= {u for u in sent if u in cm.ex.last}, lb)
            check("a write that works: no E503R line", lc == [])
        else:
            check("switch off: no E503R line, last keeps the units (old behaviour)",
                  lg == [] and all(u in cm.ex.last for u in sent if u in cm.ex.last), lg)

# --- drift fix 09.12. (village heap 20261208_111206): an unchanged order, the unit walks away from its target
def _u(uid, x, z, kind="inf"):
    return {"id": uid, "side": "A", "kind": kind, "x": x, "z": z, "men": 80, "routing": False, "moving": True}


def _tick(exd, units, orders, k, foes=()):
    st = {"tick": k, "units": list(units) + list(foes), "by_id": {u["id"]: u for u in units}}
    return exd.order_lines(st, orders)


def drift_run(path, foe_at=None, kind="inf"):
    """One unit with a move order to (0, 0); path(k) = its x at tick k. Returns the ticks with a line."""
    exd = X.Executor()
    foes = [] if foe_at is None else [dict(_u("E1.1", foe_at[0], foe_at[1]), side="E")]
    out = []
    for k in range(1, 31):
        if _tick(exd, [_u("A1.1", path(k), 0.0, kind)], {"A1.1": ("move", 0.0, 0.0, "run", 0.0)}, k, foes):
            out.append(k)
    return out, exd


check("D1 switch E503R_DRIFT_ON default True", X.E503R_DRIFT_ON is True
      and "\nE503R_DRIFT_ON = True" in open(X.__file__, encoding="utf-8").read())
o, exd = drift_run(lambda k: 200.0 - 5.0 * k)
check("D2 walking towards its target: the order goes out once (tick 1), no resend", o == [1], o)
o, exd = drift_run(lambda k: 200.0 + 10.0 * k if k > 5 else 200.0)
check("D3 walking away (10 m/s): resent, but at most once per EXE_DRIFT_GAP_S", len(o) >= 2 and o[0] == 1
      and all(b - a >= X.EXE_DRIFT_GAP_S for a, b in zip(o[1:], o[2:])), o)
check("D4 the first resend: the distance grew by more than EXE_DRIFT_M and the gap passed (tick 7)", o[1] == 7, o)
check("D5 the batch is described for the log", exd.drift_msgs and "A1.1" in exd.drift_msgs[0], exd.drift_msgs)
o, _ = drift_run(lambda k: min(260.0, 200.0 + 10.0 * k), foe_at=(262.0, 0.0))
check("D6 an enemy within EXE_DRIFT_MELEE_M: melee, no resend", o == [1], o)
exd = X.Executor()
ln = [_tick(exd, [_u("A1.1", 200.0 + 10.0 * k, 0.0)], {"A1.1": ("release",)}, k) for k in range(1, 12)]
check("D7 a released unit gets no drift resend", sum(1 for x in ln if x) == 0, ln)
o, _ = drift_run(lambda k: 200.0 + 10.0 * k if k > 5 else 200.0, kind="ship")
check("D8 a ship gets none", o == [1], o)
exd = X.Executor()
orders = {"A1.1": ("move", 0.0, 0.0, "run", 0.0), "A1.2": ("halt",)}
_tick(exd, [_u("A1.1", 100.0, 0.0), _u("A1.2", 50.0, 0.0)], orders, 1)
class _Tac:
    resend_at = 5
tac = _Tac()
check("D9 resend_all waits for resend_at", exd.resend_all(tac, {"tick": 3}, orders) == 0 and len(exd.last) == 2)
check("D10 after a ship hand-over every land order is resent once (resend_all forgets them)",
      exd.resend_all(tac, {"tick": 5}, orders) == 2 and not exd.last and tac.resend_at is None
      and exd.resend_all(tac, {"tick": 6}, orders) == 0)

if fails:
    print("RESULT e503r: %d FAILED: %s" % (len(fails), "; ".join(fails)))
    raise SystemExit(len(fails))
print("RESULT e503r: OK (0 errors)")
