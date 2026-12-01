"""R1 (owner 11.11.: "what I want is like a rout"): a withdraw task goes to the bridge as o=ID,rout
(uc:morale_behavior_rout) when the bridge reports cap rout, else as the old o=ID,withdraw; the commander's
absolute-flight filter treats a rout line like a withdraw line. Run: PYTHONPATH=. python3 test_twai_r1.py"""
import _twaipath  # noqa: F401,E402  (twai_mod\code, the tests folder and twai_dev\tools on sys.path)
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import twai_exec as X  # noqa: E402
MOD_CODE = os.path.dirname(os.path.abspath(__import__("twai_paths").__file__))   # runtime code (twai_mod/code)
X.ROUT_ON = True            # R1 is checked here; since WF1 the default is False (withdraw, rout only when forced)

FAILS = []


def check(name, ok, info=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "   -> %s" % (info,)))
    if not ok:
        FAILS.append(name)


def unit(uid, x, z, side="A"):
    return {"id": uid, "side": side, "kind": "inf", "type": "x", "x": x, "z": z, "men": 100, "routing": False,
            "moving": False, "ctl": True, "hidden": False, "visible": True, "under_fire": False, "ammo": None,
            "range": 0, "width": 20.0, "idle": True, "alt": 0.0, "bearing": 0.0}


def state(caps):
    us = [unit("A1.1", 0, 0), unit("A1.2", 30, 0), unit("E1.1", 0, 200, "E")]
    return {"tick": 10, "phase": "battle", "units": us, "by_id": {u["id"]: u for u in us}, "buildings": {},
            "vehicles": {}, "caps": caps}


plan = {"intent": "t", "groups": [{"name": "Withdraw A1.1", "units": ["A1.1"], "task": "withdraw"},
                                  {"name": "Hold", "units": ["A1.2"], "task": "halt"}]}
for caps, want in ((set(["withdraw", "rout"]), "rout"), (set(["withdraw"]), "withdraw"), (None, "withdraw")):
    ex = X.Executor()
    st = state(caps)
    ex.set_plan(plan, st)
    o = ex.step(st)
    check("caps %s: withdraw task -> %s (%s)" % (sorted(caps or []), want, o.get("A1.1")), o.get("A1.1") == (want,), o)
    ln = X.order_line("A1.1", o["A1.1"]) if hasattr(X, "order_line") else None
    if ln is not None:
        check("line %s" % ln, ln == "o=A1.1,%s" % want, ln)
    check("status says %s" % ex.status.get("A1.1"), ("rout" in ex.status.get("A1.1", "")) == (want == "rout"))
X.ROUT_ON = False
ex = X.Executor()
st = state(set(["withdraw", "rout"]))
ex.set_plan(plan, st)
check("ROUT_ON False: the old withdraw even with cap rout", ex.step(st).get("A1.1") == ("withdraw",))
src = open(os.path.join(MOD_CODE, "twai_general2.py"), encoding="utf-8").read()
check("commander: a rout line starts the absolute flight like withdraw", 'in ("withdraw", "rout") and f[0] not in ho' in src)
check("commander: retries of rout pass the hands_off filter", '("move", "withdraw", "rout")' in src)
lua = open(os.path.join(MOD_CODE, "twai_battle4f.lua"), encoding="utf-8").read()
check("bridge: cmd rout calls uc:morale_behavior_rout with its own crash guard",
      'newcall("rout", id, "morale_behavior_rout", function() uc:morale_behavior_rout() end)' in lua
      and '"withdraw", "rout"' in lua)   # MM1 added "melee" after rout in NEW_KINDS
print("\nRESULT r1: %s (%d errors)" % ("OK" if not FAILS else "ERRORS", len(FAILS)))
sys.exit(len(FAILS))
