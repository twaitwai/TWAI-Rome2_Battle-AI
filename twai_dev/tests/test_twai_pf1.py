"""test_twai_pf1.py - PF1 (twai_ridercast.py): the GN1 forecast runs before a plan task of a rider against free enemy
cavalry starts. Game test 20261123_151227 battle 1: A1.5 (javelin riders) got "shoot E1.1 then E1.3 rear" against the
enemy general's guard at 15:15:59; the forecast ran only when its javelins were gone (15:16:42, ratio 0.4).
Synthetic states, the helpers of test_twai_pt1.py. Start: python twai_dev/tests/test_twai_pf1.py"""
import _twaipath  # noqa: F401,E402
import os
import sys

_here = os.path.dirname(os.path.abspath(__file__))
_src = open(os.path.join(_here, "test_twai_pt1.py"), encoding="utf-8").read()
_ns = {"__file__": os.path.join(_here, "test_twai_pt1.py"), "__name__": "pt1_helpers"}
exec(compile(_src.split('print("--- 1. intake and locks")')[0], "test_twai_pt1_helpers", "exec"), _ns)
H = type("H", (), _ns)

import twai_cavhold as CH  # noqa: E402
import twai_forecast as FC  # noqa: E402
import twai_plancheck as PTC  # noqa: E402
import twai_plantask as PT  # noqa: E402
import twai_ridercast as PF  # noqa: E402

CH.CH1_ON = False   # CH1 judges the army ratio of riders; PF1 is tested alone here (CH1 has test_twai_ch1.py)
fails, n = [], [0]


def check(name, ok, info=""):
    n[0] += 1
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else "  <- " + str(info)))
    if not ok:
        fails.append(name)


H.TYPES["A1.7"] = ("AOR_9_Campanian_Cav", "cav")   # Equites Campaniae, the javelin riders of the session
H.POS["A1.7"] = (-30, 40, 0)
H.ROLES["A1.7"] = "hammer_right"
IDS = H.BASE + ["A1.7"]


def scene(tick, ammo=450.0, ids=IDS, **mv):
    st = H.scene(tick, ids=ids, **mv)
    if "A1.7" in st["by_id"]:
        st["by_id"]["A1.7"]["ammo"] = ammo
        st["by_id"]["A1.7"]["men"] = 75
    return st


def fresh(logs):
    t = H.tactician(logs)
    t.ask_reasons = []
    t.ask = t.ask_reasons.append
    return t


print("--- 1. Session case: javelin riders shoot the free enemy general's riders")
logs = []
t = fresh(logs)
st = scene(62)
t.observe(st)
w = PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.7", "action": "shoot", "target": "E1.1", "then": "E1.3",
                                            "then_from": "rear"}]}, st)
tk = PT.state(t)["tasks"].get("A1.7") or {}
check("1a the forecast ran at intake (log 'PF1: forecast A1.7 vs E1.1')",
      any(l.startswith("PF1: forecast A1.7 vs E1.1") for l in logs), logs)
check("1b shoot task kept but shortened (log line, pf1 info with the javelins at intake)",
      tk.get("kind") == "shoot" and (tk.get("pf1") or {}).get("a0") == 450.0
      and any(l.startswith("PF1: A1.7 shoot E1.1: forecast") and "shortened, ends at 30 % javelins" in l
              for l in logs), (tk, logs))
check("1c PF1.failed: 200 of 450 javelins left: the task goes on",
      PF.failed(t, st, dict(st["by_id"]["A1.7"], ammo=200.0), tk, st["by_id"]["E1.1"]) is None)
why = PF.failed(t, st, dict(st["by_id"]["A1.7"], ammo=130.0), tk, st["by_id"]["E1.1"])
check("1d PF1.failed: 130 of 450 (29 %): ends with a reason", (why or "").startswith("javelins down to 29 %"), why)
st2 = scene(80, ammo=120.0)
t.observe(st2)
H.tick(t, st2, H.LINE)
tk = PT.state(t)["tasks"].get("A1.7") or {}
check("1e the PT1 route: task done, failed reason, Claude asked 'Plan task broken: A1.7'",
      tk.get("status") == "done" and str(tk.get("failed")).startswith("javelins down to")
      and any(r.startswith("Plan task broken: A1.7") for r in t.ask_reasons), (tk, t.ask_reasons))
PF.PF1_ON = False
logs2 = []
t2 = fresh(logs2)
t2.observe(st)
PTC.take(t2, {"intent": "x", "tasks": [{"unit": "A1.7", "action": "shoot", "target": "E1.1"}]}, st)
tk2 = PT.state(t2)["tasks"].get("A1.7") or {}
check("1f switch off: no forecast, no pf1 info (PT1 as before)", "pf1" not in tk2 and not any(
    l.startswith("PF1") for l in logs2) and PF.failed(t2, st, dict(st["by_id"]["A1.7"], ammo=10.0), dict(
        tk2, pf1={"e": "E1.1", "a0": 450.0, "r": 0.4}), st["by_id"]["E1.1"]) is None, (tk2, logs2))
PF.PF1_ON = True

print("--- 2. Attack tasks")
logs = []
t = fresh(logs)
st = scene(100)
t.observe(st)
w = PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.1"}]}, st)
tk = PT.state(t)["tasks"].get("A1.5") or {}
check("2a a lone rider attacking free enemy cavalry: refused, refused lock, warning for the briefing",
      tk.get("kind") == "refused" and any("refused: forecast lost" in x for x in w)
      and any(l.startswith("PT1: task A1.5 on E1.1 refused: forecast lost") for l in logs), (tk, w, logs))
check("2b the refusal is in the next briefing warnings", any("forecast lost" in x for x in PT.state(t)["warn"]),
      PT.state(t)["warn"])
logs = []
t = fresh(logs)
st = scene(100, ammo=0.0)
t.observe(st)
w = PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.7", "action": "shoot", "target": "E1.1"}]}, st)
check("2c a javelin rider without javelins on a shoot task: refused (it is a melee rider now)",
      (PT.state(t)["tasks"].get("A1.7") or {}).get("kind") == "refused", (PT.state(t)["tasks"].get("A1.7"), w))
logs = []
t = fresh(logs)
st = scene(100, E1_1=(150, 300, 180), A1_4=(150, 303, 0))   # A1.4 is in melee with E1.1: E1.1 is bound
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.1"}]}, st)
check("2d enemy rider bound in melee with an own unit: no PF1 judgement, task taken",
      (PT.state(t)["tasks"].get("A1.5") or {}).get("kind") == "attack" and not any(l.startswith("PF1") for l in logs),
      (PT.state(t)["tasks"].get("A1.5"), logs))
logs = []
t = fresh(logs)
st = scene(100)
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [dict(H.TASK)]}, st)
check("2e a rider task on enemy foot (E1.4): no PF1 judgement, the task as before",
      (PT.state(t)["tasks"].get("A1.5") or {}).get("target") == "E1.4" and not any(l.startswith("PF1") for l in logs),
      logs)
logs = []
t = fresh(logs)
st = scene(100)
t.observe(st)
w = PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.4", "then": "E1.1"}]},
             st)
tk = PT.state(t)["tasks"].get("A1.5") or {}
check("2f attack then free enemy cavalry with no go: the then is dropped, the first part stays",
      tk.get("target") == "E1.4" and tk.get("then") is None and any("then E1.1 of A1.5 dropped: forecast lost" in x
                                                                    for x in w), (tk, w))
logs = []
t = fresh(logs)
st = scene(100)
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.2", "action": "attack", "target": "E1.1"}]}, st)
check("2g a foot unit on enemy cavalry: no PF1 judgement (riders only)", not any(l.startswith("PF1") for l in logs),
      logs)

logs = []
t = fresh(logs)
st = scene(100, ids=IDS + ["A1.6"], A1_5=(120, 200, 0), A1_6=(140, 200, 0), A1_7=(160, 200, 0))
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [{"unit": u, "action": "attack", "target": "E1.1"} for u in ("A1.5", "A1.6",
                                                                                                    "A1.7")]}, st)
s3 = PT.state(t)["tasks"]
check("2h three riders of one answer on E1.1: judged together (mates), all three taken, not one by one",
      all(s3[u].get("kind") == "attack" for u in ("A1.5", "A1.6", "A1.7"))
      and any(l.startswith("PF1: forecast A1.5 vs E1.1: own A1.5+") for l in logs), (s3, logs))
logs = []
t = fresh(logs)
t.battle = {"kind": "siege"}
st = scene(100)
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.1"}]}, st)
check("2i siege: PF1 does not judge (field battles only, as the 18.11. PT1 releases)",
      not any(l.startswith("PF1") for l in logs), logs)

print("--- 3. Go, then part, robustness, hooks")
_dec = FC.decide
FC.decide = lambda *a, **k: (True, 2.5)
logs = []
t = fresh(logs)
st = scene(100)
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.5", "action": "attack", "target": "E1.1"},
                                      {"unit": "A1.7", "action": "shoot", "target": "E1.1"}]}, st)
s = PT.state(t)["tasks"]
check("3a forecast go: the attack is taken and the shoot is not shortened",
      s["A1.5"].get("kind") == "attack" and s["A1.7"].get("kind") == "shoot" and "pf1" not in s["A1.7"], s)
FC.decide = _dec
logs = []
t = fresh(logs)
st = scene(100)
t.observe(st)
PTC.take(t, {"intent": "x", "tasks": [{"unit": "A1.7", "action": "shoot", "target": "E1.4", "then": "E1.1"}]}, st)
tk = PT.state(t)["tasks"]["A1.7"]
tk["part"] = 2
r1 = PF.failed(t, st, dict(st["by_id"]["A1.7"], ammo=400.0), tk, st["by_id"]["E1.1"])
check("3b shoot then on free enemy cavalry: judged once when part 2 begins (shortened from its javelins then)",
      r1 is None and (tk.get("pf1") or {}).get("a0") == 400.0 and tk.get("pf1_part2") is True, (r1, tk))
check("3c ... and it ends at 30 % of those javelins", (PF.failed(t, st, dict(st["by_id"]["A1.7"], ammo=110.0), tk,
                                                                  st["by_id"]["E1.1"]) or "").startswith("javelins"))
try:
    ok = PF.take(t, {"tick": 1}, {"id": "A1.9"}, None, "attack") == (None, None) \
        and PF.failed(t, {}, {"id": "A1.9"}, {"kind": "shoot", "pf1": {"e": "E1.1", "a0": "x"}}, {"id": "E1.1"}) is None
except Exception as ex:  # noqa: BLE001
    ok = ex
check("3d broken input never raises", ok is True, ok)
src = open(PTC.__file__, encoding="utf-8").read()
check("3e hooks in twai_plancheck: intake (take, then_bad, the pf1 info) and failed",
      "PF.take(tac, st, u, foes[tg], a, plan)" in src and "PF.then_bad(" in src and 't["pf1"] = short' in src
      and "PF.failed(tac, st, u, t, x)" in src)
check("3f switch on by default, 30 % javelins", PF.PF1_ON is True and PF.PF1_AMMO_END == 0.30)

print("%d checks, %d failed" % (n[0], len(fails)))
sys.exit(len(fails))
